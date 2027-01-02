use types::syntax::diagnostics::{Code, Fix, Span, large};
use types::syntax::{self as ast, Binary, ExprId as AstId, ExprKind as Ast, Name};
use types::{ExprId, FuncType, Type};

use crate::context::FnCx;
use crate::{Checked, Failed};
use declare::func::funcs::{Scope, has};
use declare::func::infer::Binding;
use declare::func::lent::inside;
use declare::kind::kinds::function_form;
use declare::world::in_program;
use resolve::Bound;

pub(crate) struct Maker<'d> {
    pub(crate) unit: usize,
    pub(crate) decl: &'d ast::Function,
    pub(crate) skipped: usize,
    pub(crate) of: Option<usize>,
    pub(crate) may_open: bool,
    pub(crate) known: Vec<(Name, Type)>,
}

pub(super) fn plain_name(name: &str, is_function: bool) -> &str {
    let own = name.split_once('_').filter(|_| is_function);
    let name = own.map_or(name, |(_, name)| name.strip_prefix("of_").unwrap_or(name));
    name.rsplit_once("__").map_or(name, |(name, _)| name)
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
            binding.bind(self.world, annotation, inside(&of));
            return Ok(list);
        }
        self.iterates = (!in_program(unit)).then_some(id);
        let is_open = self.world.takes_items(unit, annotation);
        let mut value =
            if is_open { self.items_given((unit, annotation), id, None)? } else { self.expr(id)? };
        if annotation.is_some_and(|annotation| self.world.takes_wait(unit, annotation)) {
            value = self.package_waits(value)?;
        }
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

    fn bind_fields(&mut self, binding: &mut Binding, of: Option<usize>, values: &[(Name, Type)]) {
        if let Some(class) = of {
            binding.found = self.world.told_by_fields(class, values);
        }
    }

    pub(crate) fn inferred(
        &mut self,
        Maker { unit, decl, skipped, of, may_open, known }: Maker,
        vars: &[Name],
        call: &ast::Call,
        span: Span,
    ) -> Checked<(Vec<Type>, Vec<Option<ExprId>>)> {
        let wanted = self.wanted.take();
        let declared = Self::declared(decl, skipped);
        let shown = Name::from(self.callee_shown(unit, &decl.name, call));
        let written = self.placed(&shown, &declared, call, span)?;
        let mut binding = Binding { unit, found: vec![None; vars.len()], vars };
        let mut hoped = Binding { unit, found: vec![None; vars.len()], vars };
        if let (Some(result), Some(wanted)) = (decl.result, &wanted) {
            hoped.bind(self.world, result, wanted);
            hoped.keep_one_of(self.world, &decl.vars);
        }
        let is_table = |id| call.keywords.iter().any(|word| word.name.is_none() && word.value == id);
        let mut made = Vec::new();
        let (mut waiting, mut values) = (Vec::new(), Vec::new());
        let places: Vec<usize> = written.iter().map(|(at, _)| at + skipped).collect();
        let mixes = has(&self.world.units[unit].module.exprs, &decl.decorators, "mixes");
        let outer = std::mem::replace(&mut self.mixes, mixes.then_some(span));
        for (at, id) in written {
            let annotation = decl.params[at + skipped].annotation;
            if let Some(annotation) = self.takes_classes(unit, annotation) {
                let classes = self.error_classes(id)?;
                binding.classes(self.world, (annotation, &decl.vars), classes);
                made.push(Some(self.literal(&ast::Literal::None, self.exprs[id].span)?));
                continue;
            }
            if let Some(inside) = self.callable_written(unit, annotation, id) {
                waiting.push((inside, id));
                made.push(None);
                continue;
            }
            let value = self.given_for(annotation, id, call, (&mut binding, &mut hoped));
            let value = value.inspect_err(|_| self.mixes = outer)?;
            values.push((decl.params[at + skipped].name.clone(), self.of(value)));
            made.push((!is_table(id)).then_some(value));
        }
        self.mixes = outer;
        self.bind_fields(&mut binding, of, &values);
        self.start_together(&mut made, span);
        binding.prefer(self.world, hoped, decl.result);
        for (inside, id) in waiting {
            self.bind_function((&mut binding, &known), inside, id)?;
        }
        binding.usual(self.world, &decl.vars)?;
        self.bind_unsaid(decl, &mut binding, &values);
        self.bind_items(decl, &mut binding, span)?;
        let found =
            binding.found.into_iter().map(|found| found.or_else(|| may_open.then_some(Type::Unknown)));
        let found: Vec<_> = found.collect();
        let given: Vec<_> = places.into_iter().zip(made.iter().copied()).collect();
        let args = self.all_told((unit, decl), (vars, found), (call, &given), span)?;
        let told: Vec<_> = known.into_iter().chain(vars.iter().cloned().zip(args.iter().cloned())).collect();
        self.within_bounds((unit, decl), &told, (&given, span))?;
        if !may_open && args.iter().any(Type::is_unknown) { Err(Failed) } else { Ok((args, made)) }
    }

    fn all_told(
        &mut self,
        (unit, decl): (usize, &ast::Function),
        (vars, found): (&[Name], Vec<Option<Type>>),
        (call, given): (&ast::Call, &[(usize, Option<ExprId>)]),
        span: Span,
    ) -> Checked<Vec<Type>> {
        if let Some(at) = found.iter().position(Option::is_none) {
            self.holds_no_items((unit, decl), call, given)?;
            let shown = self.callee_shown(unit, &decl.name, call);
            let text = format!("nothing here tells what `{}` of `{shown}` is", vars[at]);
            let fix = Fix::help("give the variable that takes the result its type");
            return self.fail_with(Code::InvalidCall, span, text, fix);
        }
        Ok(found.into_iter().flatten().collect())
    }

    fn holds_no_items(
        &mut self,
        (unit, decl): (usize, &ast::Function),
        call: &ast::Call,
        given: &[(usize, Option<ExprId>)],
    ) -> Checked<()> {
        for (at, value) in given.iter().copied() {
            let (Some(value), Some(head)) = (value, self.container(unit, decl.params[at].annotation)) else {
                continue;
            };
            let got = self.of(value);
            let is_plain = matches!(got, Type::Int | Type::Float | Type::Bool | Type::None | Type::Str);
            let is_tuple = &*head == "list" && self.world.sides_of(&got).is_some();
            if is_plain || is_tuple {
                let shown = self.callee_shown(unit, &decl.name, call);
                let article = if &*head == "Iterable" { "an" } else { "a" };
                let text =
                    format!("`{}` of `{shown}` must be {article} {head}, got {got}", decl.params[at].name);
                return self.fail(Code::InvalidArgumentType, self.tree[value].span, text);
            }
        }
        Ok(())
    }

    fn container(&self, unit: usize, annotation: Option<AstId>) -> Option<Name> {
        let exprs = &self.world.units[unit].module.exprs;
        let mut at = annotation?;
        while let Ast::Subscript(head, inside) = &exprs[at].kind {
            let name = exprs[*head].name()?;
            match self.world.special(unit, name).as_deref() {
                Some("inout" | "own") => at = *inside,
                Some("Iterable" | "Sequence") => return Some(name.clone()),
                _ => return self.world.library_class(name).map(|_| name.clone()),
            }
        }
        None
    }

    fn callee_shown<'n>(&'n self, unit: usize, name: &'n str, call: &ast::Call) -> &'n str {
        if !in_program(unit) && !self.scope.in_program() {
            return plain_name(name, self.world.is_builtin(unit, name));
        }
        self.world.input.sources.text(self.exprs[call.callee].span)
    }

    fn callable_written(
        &self,
        mut unit: usize,
        annotation: Option<AstId>,
        given: AstId,
    ) -> Option<(usize, AstId)> {
        let is_function = match &self.exprs[given].kind {
            Ast::Lambda(_) => true,
            Ast::Name(name) => !self.is_variable(name),
            Ast::Attribute(..) => true,
            Ast::Call(_) => self.binder(given).is_some(),
            _ => false,
        };
        let mut at = annotation.filter(|_| is_function)?;
        let mut seen = Vec::new();
        loop {
            let exprs = &self.world.units[unit].module.exprs;
            at = match &exprs[at].kind {
                Ast::Name(name) => {
                    let (home, Bound::Alias(written)) = self.world.bound(unit, name)? else { return None };
                    if seen.contains(&(home, written)) {
                        return None;
                    }
                    seen.push((home, written));
                    unit = home;
                    written
                }
                Ast::Subscript(of, inside) => match &exprs[*of].kind {
                    Ast::Name(name) if self.world.special(unit, name).as_deref() == Some("Callable") => {
                        return Some((unit, *inside));
                    }
                    _ => *inside,
                },
                Ast::Binary(Binary::BitOr, left, _) => *left,
                _ => return None,
            };
        }
    }

    fn left_open(&mut self, id: AstId, given: Type) -> Type {
        let Ast::Lambda(lambda) = &self.exprs[id].kind else { return given };
        let is_empty = lambda.answer().is_some_and(|made| self.is_empty_display(made));
        let info = given.class().map(|class| &self.world.infos[large(class.0)]);
        match info.filter(|_| is_empty).map(|info| (info.decl, info.args.len())) {
            Some((decl, count)) => self.world.class_type(decl, vec![Type::Unknown; count]),
            None => given,
        }
    }

    fn bind_function(
        &mut self,
        (binding, more): (&mut Binding, &[(Name, Type)]),
        (unit, inside): (usize, AstId),
        id: AstId,
    ) -> Checked<()> {
        let known = binding.vars.iter().cloned().zip(binding.found.iter().cloned());
        let known = known.map(|(name, found)| (name, found.unwrap_or(Type::Unknown)));
        let vars = known.chain(more.iter().cloned()).collect();
        let scope = Scope { unit, vars, own: None };
        let given = function_form(self.world, &scope, inside)?;
        let Some(aim) = self.aimed_at(id, Some(&given))? else {
            let made = self.expr(id)?;
            if let Some(func) = self.world.func_type(&self.of(made)).filter(|_| unit == binding.unit) {
                binding.bind_parts(self.world, inside, &func);
            }
            return Ok(());
        };
        let span = self.exprs[id].span;
        let func = match self.shown_type(&aim, span)? {
            Some(func) => FuncType { result: self.left_open(id, func.result), ..func },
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
        if unit == binding.unit {
            binding.bind_parts(self.world, inside, &func);
        }
        Ok(())
    }
}
