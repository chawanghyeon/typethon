use std::collections::BTreeMap;
use types::syntax::diagnostics::{large, small};

use types::syntax::Name;
use types::{ClassId, ExprId, ExprKind, FuncId, LocalId, Type};

use crate::context::FnCx;

#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
pub(crate) enum Start {
    Local(LocalId),
    Global(usize),
}

#[derive(Debug, Clone, PartialEq, Eq, PartialOrd, Ord)]
pub(crate) struct Spot {
    pub(crate) start: Start,
    pub(crate) fields: Vec<Name>,
}

pub(crate) type Narrowed = BTreeMap<Spot, Type>;
pub(crate) type Known = Vec<(Spot, Type)>;
pub(crate) type Sides = (Known, Known);

fn joined(one: &Narrowed, other: &Narrowed) -> Narrowed {
    let mut found = Narrowed::new();
    for (spot, kind) in one {
        if let Some(also) = other.get(spot) {
            found.insert(spot.clone(), Type::union([kind.clone(), also.clone()]));
        }
    }
    found
}

pub(crate) fn either(one: Known, other: &Known) -> Known {
    let mut found = Known::new();
    for (spot, kind) in one {
        if let Some((_, also)) = other.iter().find(|(known, _)| *known == spot) {
            found.push((spot, Type::union([kind, also.clone()])));
        }
    }
    found
}

impl Spot {
    pub(crate) fn is_of(&self, locals: &[LocalId]) -> bool {
        matches!(self.start, Start::Local(local) if locals.contains(&local))
    }
}

impl FnCx<'_, '_> {
    pub(crate) fn meet(&mut self, ways: Vec<(bool, Narrowed)>) {
        let mut left = ways.into_iter().filter(|(reached, _)| *reached).map(|(_, narrowed)| narrowed);
        let first = left.next();
        self.reached = first.is_some();
        self.narrowed = left.fold(first.unwrap_or_default(), |one, other| joined(&one, &other));
    }

    pub(crate) fn spot(&self, id: ExprId) -> Option<Spot> {
        match &self.tree[id].kind {
            ExprKind::Local(local) => Some(Spot { start: Start::Local(*local), fields: Vec::new() }),
            ExprKind::Global(at) => Some(Spot { start: Start::Global(*at), fields: Vec::new() }),
            ExprKind::Member(of) | ExprKind::Copy(of) => self.spot(*of),
            ExprKind::Field(of, at) => {
                let mut spot = self.spot(*of)?;
                spot.fields.push(self.field_name(&self.tree[*of].of, *at));
                Some(spot)
            }
            _ => None,
        }
    }

    pub(crate) fn tested_spot(&self, id: ExprId) -> Option<Spot> {
        match &self.tree[id].kind {
            ExprKind::Block(_, of) | ExprKind::Member(of) => self.tested_spot(*of),
            _ => self.spot(id),
        }
    }

    fn field_name(&self, of: &Type, at: usize) -> Name {
        let class = of.class().map(|id| &self.world.classes[id]);
        let field = class.and_then(|class| class.fields.get(at));
        field.map_or_else(|| Name::from(at.to_string()), |field| field.name.clone())
    }

    pub(crate) fn still(&self, spot: &Spot, kind: &Type) -> bool {
        self.narrowed.get(spot).is_some_and(|now| self.world.fits(now, kind))
    }

    pub(crate) fn back_to(&mut self, mut outer: Narrowed) {
        outer.retain(|spot, kind| self.still(spot, kind));
        self.narrowed = outer;
    }

    pub(crate) fn narrow(&mut self, known: &Known) {
        self.put.retain(|spot| known.iter().all(|(one, _)| one != spot));
        self.narrowed.extend(known.iter().cloned());
    }

    pub(crate) fn read(&mut self, id: ExprId) -> ExprId {
        let Some(kind) = self.spot(id).and_then(|spot| self.narrowed.get(&spot)).cloned() else {
            return id;
        };
        self.seen_as(id, kind)
    }

    pub(crate) fn seen_as(&mut self, id: ExprId, kind: Type) -> ExprId {
        let expr = &self.tree[id];
        if expr.of == kind || kind == Type::Never {
            return id;
        }
        let span = expr.span;
        if matches!(kind, Type::Part(_)) && expr.of == *kind.plain() {
            return self.seen_part(id, kind);
        }
        if self.world.is_any(&self.of(id)) {
            return self.any_seen(id, &kind).unwrap_or(id);
        }
        self.add(ExprKind::Member(id), kind, span)
    }

    pub(crate) fn walked_to(&self, spot: &Spot) -> (Vec<ClassId>, Vec<Type>) {
        let start = match spot.start {
            Start::Local(local) => self.locals[large(local.0)].kind.clone(),
            Start::Global(at) => self.world.values[at].kind.clone().unwrap_or(Type::Unknown),
        };
        let (mut found, mut now) = (Vec::new(), vec![start]);
        for name in &spot.fields {
            let above = now.iter().flat_map(|of| self.world.unlent_members(of)).collect::<Vec<_>>();
            found.extend(above.iter().filter_map(Type::class));
            now = above.iter().flat_map(|of| self.part_kinds(of, name)).collect();
        }
        (found, now)
    }

    fn part_kinds(&self, of: &Type, name: &Name) -> Vec<Type> {
        if let Type::Tuple(all) = of {
            return name.parse::<usize>().ok().and_then(|at| all.get(at)).cloned().into_iter().collect();
        }
        let Some(class) = of.class() else {
            return Vec::new();
        };
        let classes = &self.world.classes;
        let below =
            classes.0.iter().enumerate().filter(|(at, _)| classes.is_below(ClassId(small(*at)), class));
        let fields = below.flat_map(|(_, class)| class.fields.iter());
        fields.filter(|field| field.name == *name).map(|field| field.kind.clone()).collect()
    }

    pub(crate) fn runs_program(&self, func: FuncId, args: &[ExprId]) -> bool {
        if !self.scope.in_program() || self.narrowed.is_empty() {
            return false;
        }
        let is_own = |of: &Type| match of {
            Type::Func(_) => true,
            _ => of.class().is_some_and(|id| {
                let info = &self.world.infos[large(id.0)];
                let class = &self.world.classes[id];
                class.is_iterator || class.is_function || self.world.class_decls[info.decl].in_program()
            }),
        };
        self.world.func(func).scope.in_program()
            || args.iter().any(|arg| crate::lent::inside(&self.tree[*arg].of).members().iter().any(is_own))
    }
}
