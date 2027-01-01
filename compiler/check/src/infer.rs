use types::syntax::diagnostics::{Code, Fix, Span, large};
use types::syntax::{self as ast, Binary, ExprId as AstId, ExprKind as Ast, Name};
use types::{ExprId, FuncType, Type};

use crate::context::FnCx;
use crate::funcs::Scope;
use crate::kinds::{function_form, stands_as};
use crate::world::World;
use crate::world::in_program;
use crate::{Checked, Failed};

pub(crate) struct Maker<'d> {
    pub(crate) unit: usize,
    pub(crate) decl: &'d ast::Function,
    pub(crate) skipped: usize,
    pub(crate) of: Option<usize>,
    pub(crate) known: Vec<(Name, Type)>,
}

pub(crate) struct Binding<'v> {
    pub(crate) unit: usize,
    pub(crate) vars: &'v [Name],
    pub(crate) found: Vec<Option<Type>>,
}

pub(crate) fn plain_name(name: &str, is_function: bool) -> &str {
    let own = name.split_once('_').filter(|_| is_function);
    let name = own.map_or(name, |(_, name)| name.strip_prefix("of_").unwrap_or(name));
    name.rsplit_once("__").map_or(name, |(name, _)| name)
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

    fn leave(&mut self, world: &World, annotation: AstId, got: &Type) {
        let mut held = Binding { unit: self.unit, vars: self.vars, found: vec![None; self.vars.len()] };
        held.bind(world, annotation, got);
        let is_plain = held.found.iter().flatten().all(|one| one == got);
        for (hope, held) in self.found.iter_mut().zip(held.found).filter(|_| !is_plain) {
            if held.is_some_and(|held| !held.is_unknown()) {
                *hope = None;
            }
        }
    }

    fn prefer(&mut self, world: &World, hoped: Binding) {
        for (known, hope) in self.found.iter_mut().zip(hoped.found) {
            let is_wider =
                hope.as_ref().is_some_and(|hope| known.as_ref().is_none_or(|one| world.fits(one, hope)));
            if is_wider {
                *known = hope;
            }
        }
    }

    pub(crate) fn bind(&mut self, world: &World, pattern: AstId, got: &Type) {
        let exprs = &world.units[self.unit].module.exprs;
        match &exprs[pattern].kind {
            Ast::Name(name) => {
                self.set(world, name, got);
            }
            Ast::Binary(Binary::BitOr, left, right) => {
                let rest = got.without(|one| *one == Type::None);
                self.bind(world, *left, &rest);
                self.bind(world, *right, &rest);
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

    fn bind_parts(&mut self, world: &World, inside: AstId, func: &FuncType) {
        if let Ast::Tuple(parts) = &world.units[self.unit].module.exprs[inside].kind {
            self.of_function(world, parts, func);
        }
    }

    fn args_of(&self, world: &World, name: &Name, got: &Type) -> Vec<Type> {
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
            _ => self.args_of(world, name, got),
        };
        for (part, kind) in parts.into_iter().zip(given) {
            self.bind(world, part, &kind);
        }
    }
}

impl World<'_> {
    pub(crate) fn told_by_place(&self, (unit, at): (usize, usize), given: &FuncType) -> Option<Vec<Type>> {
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

impl FnCx<'_, '_> {
    fn given_for(
        &mut self,
        annotation: Option<AstId>,
        id: AstId,
        call: &ast::Call,
        (binding, hoped): (&mut Binding, &mut Binding),
    ) -> Checked<ExprId> {
        let unit = binding.unit;
        let wraps = annotation.and_then(|annotation| self.world.wrapper(unit, annotation));
        if let (Ast::Star(all), Some(annotation)) = (&self.exprs[id].kind, annotation) {
            let list = self.started(*all, wraps, call.callee)?;
            let class = self.of(list).class().ok_or(Failed)?;
            let of = self.world.infos[large(class.0)].args.first().cloned().ok_or(Failed)?;
            binding.bind(self.world, annotation, &of);
            return Ok(list);
        }
        self.iterates = (!in_program(unit)).then_some(id);
        let is_open = self.world.takes_items(unit, annotation);
        let mut value = if is_open { self.items_for(id, None)? } else { self.expr(id)? };
        if let Some(wraps) = wraps {
            self.told_task(call.callee, &self.of(value), value)?;
            value = self.wrapped_wait(wraps, value)?;
        }
        if let Some(annotation) = annotation {
            let got = self.of(value);
            let got = if in_program(unit) { self.world.unlent(&got) } else { got };
            binding.bind(self.world, annotation, &got);
            hoped.leave(self.world, annotation, &got);
        }
        Ok(value)
    }

    pub(crate) fn inferred(
        &mut self,
        Maker { unit, decl, skipped, of, known }: Maker,
        vars: &[Name],
        call: &ast::Call,
        span: Span,
    ) -> Checked<(Vec<Type>, Vec<Option<ExprId>>)> {
        let wanted = self.wanted.take();
        let declared = Self::declared(decl, skipped);
        let written = self.placed(&decl.name, &declared, call, span)?;
        let mut binding = Binding { unit, found: vec![None; vars.len()], vars };
        let mut hoped = Binding { unit, found: vec![None; vars.len()], vars };
        if let (Some(result), Some(wanted)) = (decl.result, &wanted) {
            hoped.bind(self.world, result, wanted);
        }
        let mut made = Vec::new();
        let (mut waiting, mut values) = (Vec::new(), Vec::new());
        for (at, id) in written {
            if let Some(inside) = self.callable_written(unit, decl.params[at + skipped].annotation, id) {
                waiting.push((inside, id));
                made.push(None);
                continue;
            }
            let annotation = decl.params[at + skipped].annotation;
            let value = self.given_for(annotation, id, call, (&mut binding, &mut hoped))?;
            values.push((decl.params[at + skipped].name.clone(), self.of(value)));
            made.push(Some(value));
        }
        if let Some(class) = of {
            binding.found = self.world.told_by_fields(class, &values);
        }
        self.start_together(&mut made, span);
        binding.prefer(self.world, hoped);
        for (inside, id) in waiting {
            self.bind_function((&mut binding, &known), inside, id)?;
        }
        let mut args = Vec::new();
        for (name, found) in vars.iter().zip(binding.found) {
            let Some(found) = found else {
                self.holds_no_items((unit, decl), (skipped, call), &made)?;
                let shown = self.callee_shown(unit, &decl.name, call);
                let text = format!("nothing here tells what `{name}` of `{shown}` is");
                let fix = Fix::help("give the variable that takes the result its type");
                return self.fail_with(Code::InvalidCall, span, text, fix);
            };
            args.push(found);
        }
        if args.iter().any(Type::is_unknown) { Err(Failed) } else { Ok((args, made)) }
    }

    fn holds_no_items(
        &mut self,
        (unit, decl): (usize, &ast::Function),
        (skipped, call): (usize, &ast::Call),
        made: &[Option<ExprId>],
    ) -> Checked<()> {
        let params = decl.params.iter().skip(skipped);
        for ((param, id), value) in params.zip(&call.args).zip(made.iter().flatten()) {
            let exprs = &self.world.units[unit].module.exprs;
            let Some(Ast::Subscript(head, _)) = param.annotation.map(|id| &exprs[id].kind) else {
                continue;
            };
            let head = exprs[*head].name().filter(|head| self.world.library_class(head).is_some());
            let got = self.of(*value);
            let is_plain = matches!(got, Type::Int | Type::Float | Type::Bool | Type::None | Type::Str);
            if let Some(head) = head.filter(|_| is_plain) {
                let shown = self.callee_shown(unit, &decl.name, call);
                let text = format!("`{}` of `{shown}` must be a {head}, got {got}", param.name);
                return self.fail(Code::InvalidArgumentType, self.exprs[*id].span, text);
            }
        }
        Ok(())
    }

    fn callee_shown<'n>(&'n self, unit: usize, name: &'n str, call: &ast::Call) -> &'n str {
        if !in_program(unit) && !self.scope.in_program() {
            return plain_name(name, true);
        }
        self.world.input.sources.text(self.exprs[call.callee].span)
    }

    fn callable_written(&self, unit: usize, annotation: Option<AstId>, given: AstId) -> Option<AstId> {
        let is_function = match &self.exprs[given].kind {
            Ast::Lambda(_) => true,
            Ast::Name(name) => !self.is_variable(name),
            Ast::Attribute(..) => true,
            _ => false,
        };
        let exprs = &self.world.units[unit].module.exprs;
        let mut at = annotation.filter(|_| is_function)?;
        loop {
            at = match &exprs[at].kind {
                Ast::Subscript(of, inside) => match &exprs[*of].kind {
                    Ast::Name(name) if self.world.special(unit, name).as_deref() == Some("Callable") => {
                        return Some(*inside);
                    }
                    _ => *inside,
                },
                Ast::Binary(Binary::BitOr, left, _) => *left,
                _ => return None,
            };
        }
    }

    fn bind_function(
        &mut self,
        (binding, more): (&mut Binding, &[(Name, Type)]),
        inside: AstId,
        id: AstId,
    ) -> Checked<()> {
        let known = binding.vars.iter().cloned().zip(binding.found.iter().cloned());
        let known = known.map(|(name, found)| (name, found.unwrap_or(Type::Unknown)));
        let vars = known.chain(more.iter().cloned()).collect();
        let scope = Scope { unit: binding.unit, vars, own: None };
        let given = function_form(self.world, &scope, inside)?;
        let Some(aim) = self.aimed_at(id, Some(&given))? else {
            let made = self.expr(id)?;
            if let Some(func) = self.world.func_type(&self.of(made)) {
                binding.bind_parts(self.world, inside, &func);
            }
            return Ok(());
        };
        let span = self.exprs[id].span;
        let func = match self.shown_type(&aim, span)? {
            Some(func) => func,
            None => {
                let front = aim.front.iter().map(|(value, _)| *value).collect::<Vec<_>>();
                let mut args = front;
                for (_, kind) in &given.params {
                    let local = self.hidden(kind.clone(), span);
                    args.push(self.add(types::ExprKind::Local(local), kind.clone(), span));
                }
                let made = self.aimed(&aim.target, args, span)?;
                FuncType { params: given.params.clone(), result: self.of(made) }
            }
        };
        binding.bind_parts(self.world, inside, &func);
        Ok(())
    }
}
