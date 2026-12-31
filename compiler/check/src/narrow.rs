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
            ExprKind::Block(_, of) => self.spot(*of),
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

    pub(crate) fn changed(&mut self, id: ExprId) {
        let Some(spot) = self.spot(id) else {
            return;
        };
        self.narrowed.retain(|known, _| {
            let is_inside = known.start == spot.start && known.fields.starts_with(&spot.fields);
            let last = spot.fields.last();
            !is_inside && !last.is_some_and(|last| known.fields.contains(last))
        });
    }

    pub(crate) fn changed_inside_of(&mut self, id: ExprId) {
        let seen = match self.tree[id].kind {
            ExprKind::Member(_) => {
                self.spot(id).and_then(|spot| self.narrowed.get(&spot).cloned().map(|kind| (spot, kind)))
            }
            _ => None,
        };
        self.changed(id);
        self.forget_other_names(id);
        self.narrowed.extend(seen);
    }

    fn forget_other_names(&mut self, id: ExprId) {
        let own = self.of(id);
        let classes = &self.world.classes;
        if classes.is_shared(&own) {
            return;
        }
        let known = std::mem::take(&mut self.narrowed);
        let is_told = |spot: &Spot| {
            let holders = self.holders(spot);
            classes.reaches(vec![own.clone()], |one| {
                one.class().is_some_and(|one| {
                    holders.iter().any(|of| classes.is_below(*of, one) || classes.is_below(one, *of))
                })
            })
        };
        self.narrowed = known.into_iter().filter(|(spot, _)| !is_told(spot)).collect();
    }

    fn holders(&self, spot: &Spot) -> Vec<ClassId> {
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
        found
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
        if self.scope.unit > 0 || self.narrowed.is_empty() {
            return false;
        }
        let is_own = |of: &Type| match of {
            Type::Func(_) => true,
            _ => of.class().is_some_and(|id| {
                let info = &self.world.infos[large(id.0)];
                let class = &self.world.classes[id];
                class.is_iterator || class.is_function || self.world.class_decls[info.decl].unit == 0
            }),
        };
        self.world.func(func).scope.unit == 0
            || args.iter().any(|arg| crate::lent::inside(&self.tree[*arg].of).members().iter().any(is_own))
    }

    pub(crate) fn values_may_change(&mut self) {
        let is_part = |of: &Type| of.members().iter().any(|one| matches!(one, Type::Part(_)));
        let kept = self.narrowed.clone();
        self.may_change();
        let outer = crate::nested::given_outside(self.body);
        let is_outer = |spot: &Spot| match spot.start {
            Start::Local(local) => outer.contains(&self.locals[large(local.0)].name),
            Start::Global(_) => false,
        };
        self.narrowed.retain(|spot, of| !is_part(of) || !is_outer(spot));
        self.narrowed.extend(kept.into_iter().filter(|(_, of)| !is_part(of)));
    }

    pub(crate) fn may_change(&mut self) {
        let values = &self.world.values;
        let units = &self.world.units;
        self.narrowed.retain(|known, _| match known.start {
            Start::Global(at) => !units[values[at].unit].found.values[values[at].at].changes,
            Start::Local(local) => {
                let name = &self.locals[large(local.0)].name;
                let is_used =
                    !known.fields.is_empty() && (self.scope.unit > 0 || self.inside.1.contains(name));
                !is_used && !self.inside.0.contains(name)
            }
        });
    }

    pub(crate) fn forget(&mut self, names: &[Name]) {
        let locals: Vec<LocalId> = names.iter().filter_map(|name| self.names.get(name)).copied().collect();
        self.narrowed.retain(|known, _| !known.is_of(&locals));
    }

    pub(crate) fn enter_loop(&mut self, names: &[Name], fields: &[Name], calls: bool) {
        self.may_change();
        self.forget(names);
        self.narrowed.retain(|known, _| {
            let is_field = !known.fields.is_empty() && calls;
            !is_field && !known.fields.iter().any(|field| fields.contains(field))
        });
    }
}
