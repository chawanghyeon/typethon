use types::syntax::diagnostics::{large, small};
use types::syntax::{Binary, ExprId as AstId, ExprKind as Ast, Name, TypeVar};
use types::{ClassId, FuncType, Type};

use crate::Checked;
use crate::func::funcs::Scope;
use crate::kind::kinds::{annotated, stands_as};
use crate::name::names::classes;
use crate::world::World;

pub struct Binding<'v> {
    pub unit: usize,
    pub vars: &'v [Name],
    pub found: Vec<Option<Type>>,
}

impl Binding<'_> {
    fn set(&mut self, world: &World, name: &Name, got: &Type) -> bool {
        let Some(at) = self.vars.iter().position(|var| var == name) else {
            return false;
        };
        let slot = &mut self.found[at];
        match slot {
            Some(known) if !known.is_unknown() && (got.is_unknown() || world.fits(got, known)) => {}
            Some(known) if !known.is_unknown() && !world.fits(known, got) => {}
            _ => *slot = Some(got.clone()),
        }
        true
    }

    pub fn usual(&mut self, world: &mut World, vars: &[TypeVar]) -> Checked<()> {
        let scope = Scope { unit: self.unit, vars: Vec::new(), own: None };
        for (name, found) in self.vars.iter().zip(&mut self.found).filter(|(_, found)| found.is_none()) {
            if let Some(usual) = vars.iter().find(|var| var.name == *name).and_then(|var| var.default) {
                *found = Some(annotated(world, &scope, usual)?);
            }
        }
        Ok(())
    }

    pub fn classes(&mut self, world: &World, (annotation, vars): (AstId, &[TypeVar]), more: Vec<Type>) {
        let Ast::Subscript(_, inside) = world.units[self.unit].module.exprs[annotation].kind else { return };
        let name = world.units[self.unit].module.exprs[inside].name();
        let is_bound = vars.iter().any(|var| Some(&var.name) == name && var.bound.is_some());
        if let Some(at) = self.vars.iter().position(|var| Some(var) == name) {
            if let ([only], true) = (more.as_slice(), is_bound) {
                self.found[at] = Some(only.clone());
                return;
            }
            let known = match self.found[at].take() {
                Some(Type::Tuple(all)) => all.to_vec(),
                _ => Vec::new(),
            };
            self.found[at] = Some(Type::Tuple([known, more].concat().into()));
        }
    }

    pub fn keep_one_of(&mut self, world: &World, vars: &[TypeVar]) {
        let exprs = &world.units[self.unit].module.exprs;
        for (name, found) in self.vars.iter().zip(&mut self.found) {
            let bound = vars.iter().find(|var| var.name == *name).and_then(|var| var.bound);
            if bound.is_some_and(|id| matches!(exprs[id].kind, Ast::Tuple(_))) {
                found.take_if(|found| matches!(found, Type::Union(_)));
            }
        }
    }

    pub fn leave(&mut self, world: &World, annotation: AstId, got: &Type) {
        let mut held = Binding { unit: self.unit, vars: self.vars, found: vec![None; self.vars.len()] };
        held.bind(world, annotation, got);
        let is_plain = held.found.iter().flatten().all(|one| one == got);
        for (hope, held) in self.found.iter_mut().zip(held.found).filter(|_| !is_plain) {
            if held.is_some_and(|held| !held.is_unknown()) {
                *hope = None;
            }
        }
    }

    pub fn prefer(&mut self, world: &World, hoped: Binding, result: Option<AstId>) {
        let exprs = &world.units[self.unit].module.exprs;
        let is_inside = result.is_some_and(|result| matches!(exprs[result].kind, Ast::Subscript(..)));
        let is_open = |one: &Type| one.class().is_some_and(|class| world.classes[class].is_protocol);
        let tells = |hope: &Type| is_inside || !hope.members().iter().any(is_open);
        for (known, hope) in self.found.iter_mut().zip(hoped.found) {
            let is_wider = hope
                .as_ref()
                .is_some_and(|hope| known.as_ref().is_none_or(|one| tells(hope) && world.fits(one, hope)));
            if is_wider {
                *known = hope;
            }
        }
    }

    pub fn bind(&mut self, world: &World, pattern: AstId, got: &Type) {
        let exprs = &world.units[self.unit].module.exprs;
        match &exprs[pattern].kind {
            Ast::Name(name) => {
                self.set(world, name, got);
            }
            Ast::Binary(Binary::BitOr, left, right) => {
                self.bind_sides(world, (*left, *right), got);
            }
            Ast::Subscript(of, inside) => {
                let Ast::Name(name) = &exprs[*of].kind else {
                    return;
                };
                let special = world.special(self.unit, name);
                match special.as_deref() {
                    Some("inout" | "own" | "borrow" | "Optional") => self.bind(world, *inside, got),
                    Some(what) if let Some(name) = stands_as(what) => {
                        self.inside(world, &Name::from(name), *inside, got);
                    }
                    _ if matches!(&**name, "Lent" | "To") => self.bind(world, *inside, got),
                    _ => self.inside(world, name, *inside, got),
                }
            }
            _ => {}
        }
    }

    fn bind_sides(&mut self, world: &World, (left, right): (AstId, AstId), got: &Type) {
        let rest = got.without(|one| *one == Type::None);
        for (side, other) in [(left, right), (right, left)] {
            let left_over = rest
                .without(|one| self.is_named_by(world, other, one) && !self.is_named_by(world, side, one));
            if !left_over.members().is_empty() {
                self.bind(world, side, &left_over);
            }
        }
    }

    fn is_named_by(&self, world: &World, pattern: AstId, one: &Type) -> bool {
        let exprs = &world.units[self.unit].module.exprs;
        match &exprs[pattern].kind {
            Ast::Binary(Binary::BitOr, left, right) => {
                self.is_named_by(world, *left, one) || self.is_named_by(world, *right, one)
            }
            Ast::Subscript(of, _) if let Ast::Name(name) = &exprs[*of].kind => {
                let is_function = world.special(self.unit, name).as_deref() == Some("Callable");
                if is_function {
                    world.func_type(one).is_some()
                } else {
                    !self.args_of(world, name, one, 0).is_empty()
                }
            }
            _ => false,
        }
    }

    pub fn bind_base(&mut self, world: &World, bound: AstId, got: &Type) -> bool {
        let exprs = &world.units[self.unit].module.exprs;
        let Ast::Subscript(of, _) = exprs[bound].kind else { return false };
        let is_above = exprs[of].name().is_some_and(|name| !self.args_of(world, name, got, 0).is_empty());
        if is_above {
            self.bind(world, bound, got);
        }
        is_above
    }

    fn of_function(&mut self, world: &World, parts: &[AstId], func: &FuncType) {
        let exprs = &world.units[self.unit].module.exprs;
        if let [params, result] = parts
            && let Ast::List(params) = &exprs[*params].kind
        {
            for (param, (_, kind)) in params.iter().zip(&func.params) {
                self.bind(world, *param, kind);
            }
            self.bind(world, *result, &func.result);
        }
    }

    pub fn bind_parts(&mut self, world: &World, inside: AstId, func: &FuncType) {
        if let Ast::Tuple(parts) = &world.units[self.unit].module.exprs[inside].kind {
            self.of_function(world, parts, func);
        }
    }

    fn args_of(&self, world: &World, name: &Name, got: &Type, count: usize) -> Vec<Type> {
        if count == 1 && world.is_any(got) {
            return vec![got.clone()];
        }
        if world.special(self.unit, name).as_deref() == Some("IO") {
            return world.item_of_file(got).into_iter().collect();
        }
        let wanted = world.class_named(self.unit, name);
        let above = got.class().map(|class| world.classes.lines_above(class)).unwrap_or_default();
        let infos = above.into_iter().map(|id| &world.infos[large(id.0)]);
        infos
            .filter(|info| Some(info.decl) == wanted)
            .map(|info| info.args.clone())
            .next()
            .unwrap_or_default()
    }

    fn inside(&mut self, world: &World, name: &Name, inside: AstId, got: &Type) {
        let exprs = &world.units[self.unit].module.exprs;
        let parts = match &exprs[inside].kind {
            Ast::Tuple(all) => all.clone(),
            _ => vec![inside],
        };
        let given = match (got, &**name) {
            (Type::Tuple(all), "tuple") => all.to_vec(),
            (Type::Raw(of), "Raw") => vec![(**of).clone()],
            _ if let Some((_, result)) = world.iterated(got)
                && parts.len() == 1
                && world.special(self.unit, name).as_deref() == Some("Awaitable") =>
            {
                vec![result]
            }
            _ if let Some((gives, result)) = world.iterated(got) => vec![gives, Type::None, result],
            _ if let Some(func) = world.func_type(got) => return self.of_function(world, &parts, &func),
            _ => self.args_of(world, name, got, parts.len()),
        };
        for (part, kind) in parts.into_iter().zip(given) {
            self.bind(world, part, &kind);
        }
    }
}

impl World<'_> {
    fn item_of_file(&self, file: &Type) -> Option<Type> {
        let decl = Some(self.infos[large(file.class()?.0)].decl);
        if decl == self.library_class(classes::TEXT_IO) {
            return Some(Type::Str);
        }
        let bytes =
            self.library_class(classes::BYTES).filter(|_| decl == self.library_class(classes::BINARY_IO))?;
        let at = self.infos.iter().position(|info| info.decl == bytes)?;
        Some(self.type_of(ClassId(small(at))))
    }

    pub fn told_by_place(&self, (unit, at): (usize, usize), given: &FuncType) -> Option<Vec<Type>> {
        let (decl, _) = self.units[unit].found.functions[at];
        let vars = self.vars_of(unit, decl);
        let mut binding = Binding { unit, found: vec![None; vars.len()], vars: &vars };
        for (param, (_, kind)) in decl.params.iter().zip(&given.params) {
            binding.bind(self, param.annotation?, kind);
        }
        let found: Vec<Type> = binding.found.into_iter().collect::<Option<_>>()?;
        (!found.iter().any(Type::is_unknown)).then_some(found)
    }
}
