use resolve::Bound;
use types::syntax::diagnostics::{Code, Fix, Span};
use types::syntax::{self as ast, ExprKind as Ast, Literal, Name, Passing};
use types::{Constant, ExprId, FuncId, FuncType, Mode, ParamType, Type};

use crate::call::args::Sent;
use crate::call::functions::Aim;
use crate::context::FnCx;
use crate::{Checked, Failed};
use declare::func::funcs::{Func, Key, Scope, has};
use declare::func::functions::{CALLS, Target, param};
use declare::world::in_program;

const KEEPS: &str = "keeps_call";

pub(crate) struct Maker<'a> {
    unit: usize,
    decl: &'a ast::Function,
    call: &'a ast::Call,
}

impl<'a> FnCx<'_, 'a> {
    pub(crate) fn binder(&self, id: ast::ExprId) -> Option<Maker<'a>> {
        let Ast::Call(call) = &self.exprs[id].kind else { return None };
        let (unit, bound) = match &self.exprs[call.callee].kind {
            Ast::Name(name) if !self.is_variable(name) => self.world.bound(self.scope.unit, name)?,
            Ast::Attribute(of, name) => self.of_module(*of, name)?,
            _ => return None,
        };
        let Bound::Function(at) = bound else { return None };
        if in_program(unit) {
            return None;
        }
        let at = self.variant((unit, at), call, false).unwrap_or(at);
        let of = &self.world.units[unit];
        let decl = of.found.functions[at].0;
        let exprs = &of.module.exprs;
        let gives = decl.answer().is_some_and(|id| matches!(exprs[id].kind, Ast::Lambda(_)));
        (gives || ["binds", KEEPS].iter().any(|how| has(exprs, &decl.decorators, how))).then_some(Maker {
            unit,
            decl,
            call,
        })
    }

    pub(super) fn aim_made(
        &mut self,
        Maker { unit, decl, call }: Maker<'a>,
        given: Option<&FuncType>,
        span: Span,
    ) -> Checked<Option<Aim>> {
        let exprs = &self.world.units[unit].module.exprs;
        let Some(Ast::Lambda(inner)) = decl.answer().map(|id| &exprs[id].kind) else {
            return self.aim_bound_to(call, given, span);
        };
        let Some(given) = given else {
            return self.no_value(&decl.name, span);
        };
        if !call.keywords.is_empty() || call.args.len() != decl.params.len() {
            return self.miscounted(&decl.name, call.args.len() + call.keywords.len(), span);
        }
        if given.params.len() != inner.params.len() {
            let text = format!(
                "`{}` gives a function of {} argument(s), and its place gives {}",
                decl.name,
                inner.params.len(),
                given.params.len()
            );
            return self.fail(Code::InvalidArgumentType, span, text);
        }
        let (mut told, mut front, mut params, mut kinds) = (Vec::new(), Vec::new(), Vec::new(), Vec::new());
        for (own, arg) in decl.params.iter().zip(&call.args) {
            if let Ast::Literal(value) = &self.exprs[*arg].kind
                && let Some(constant) = Constant::of(value)
            {
                told.push((own.name.clone(), value.clone()));
                kinds.push(Type::values(vec![constant]));
                continue;
            }
            let value = self.expr(*arg)?;
            front.push((value, Mode::Read));
            kinds.push(self.of(value));
            params.push(param(&own.name, self.of(value), Mode::Read));
        }
        let start = self.world.units[unit].module.exprs[decl.answer().ok_or(Failed)?].span;
        let gets = inner.params.iter().zip(&given.params);
        params.extend(gets.map(|(own, (mode, kind))| param(&own.name, kind.clone(), *mode)));
        kinds.extend(given.params.iter().map(|(_, kind)| kind.clone()));
        let key = Key::Given { file: start.file, at: start.start, kinds };
        let func = match self.world.made.get(&key) {
            Some(id) => *id,
            None => {
                let scope = Scope { unit, vars: Vec::new(), own: None };
                let mut func = Func::written(scope, inner, start);
                (func.params, func.captured, func.told) = (Some(params), front.len(), told);
                self.world.push(key, func)
            }
        };
        self.world.function(func);
        Ok(Some(Aim { target: Target::Function(func), front }))
    }

    pub(crate) fn told_literal(&self, name: &Name) -> Option<Literal> {
        if self.scope.in_program() {
            return None;
        }
        let told = &self.world.func(self.id).told;
        told.iter().find(|(known, _)| known == name).map(|(_, value)| value.clone())
    }

    fn is_open_function(&self, id: ast::ExprId) -> bool {
        let found = match &self.exprs[id].kind {
            Ast::Lambda(_) => return true,
            Ast::Name(name) if !self.is_variable(name) => self.world.bound(self.scope.unit, name),
            Ast::Attribute(of, name) => self.of_module(*of, name),
            _ => None,
        };
        let Some((unit, Bound::Function(at))) = found else { return false };
        self.world.is_generic(unit, self.world.units[unit].found.functions[at].0)
    }

    fn aim_bound_to(
        &mut self,
        call: &ast::Call,
        given: Option<&FuncType>,
        span: Span,
    ) -> Checked<Option<Aim>> {
        let Some((func, args)) = call.args.split_first() else {
            return self.miscounted("partial", 0, span);
        };
        let is_star = |id: &ast::ExprId| matches!(self.exprs[*id].kind, Ast::Star(_));
        if args.iter().any(is_star) || call.keywords.iter().any(|word| word.name.is_none()) {
            return self.unsupported("`*` or `**` in the arguments that a function is bound to", span);
        }
        if self.is_open_function(*func) {
            return self.aim_open(*func, (call, args), given, span);
        }
        let (aim, is_class) = self.aim_to_bind(*func)?;
        let params = self.left_params(&aim).unwrap_or_default();
        let func = self.function_aimed(&aim);
        let mut front = aim.front;
        for (at, arg) in args.iter().enumerate() {
            front.push(self.bound_value(params.get(at), *arg)?);
        }
        if call.keywords.is_empty() && !is_class {
            return Ok(Some(Aim { target: aim.target, front }));
        }
        let Some(func) = func else {
            let text = "a builtin or a class without `__init__` takes no bound keyword here";
            let help = Fix::help("write a lambda or a `def` that calls it with the keyword");
            return self.fail_with(Code::LentFunction, span, text, help);
        };
        self.aim_by_name(func, (&call.keywords, front), span).map(Some)
    }

    fn aim_to_bind(&mut self, func: ast::ExprId) -> Checked<(Aim, bool)> {
        let Some(aim) = self.aimed_at(func, None)? else {
            let made = self.expr(func)?;
            return Ok((
                Aim { target: Target::Method(CALLS.into()), front: vec![(made, Mode::Read)] },
                false,
            ));
        };
        Ok(match self.maker_of(&aim.target) {
            Some(func) => (Aim { target: Target::Function(func), front: aim.front }, true),
            None => (aim, false),
        })
    }

    fn maker_of(&mut self, target: &Target) -> Option<FuncId> {
        let class = match target {
            Target::Class(decl) if self.world.class_vars(*decl).is_empty() => {
                self.world.class(*decl, Vec::new())
            }
            Target::Filled(class) => *class,
            _ => return None,
        };
        self.world.method(class, "__init__")
    }

    fn aim_by_name(
        &mut self,
        func: FuncId,
        (words, mut front): (&[ast::Keyword], Vec<(ExprId, Mode)>),
        span: Span,
    ) -> Checked<Aim> {
        let params = self.world.func(func).params.clone().ok_or(Failed)?;
        let count = front.len();
        let mut places = Vec::new();
        for word in words {
            let name = word.name.clone().ok_or(Failed)?;
            let own = |one: &ParamType| {
                one.name == name && matches!(one.passing, Passing::Either | Passing::Keyword)
            };
            let Some(at) = params.iter().position(own).filter(|at| *at >= count && !places.contains(at))
            else {
                let text = format!("`{}` has no parameter `{name}` left to bind", self.world.func(func).name);
                return self.fail(Code::InvalidArguments, word.span, text);
            };
            front.push(self.bound_value(params.get(at), word.value)?);
            places.push(at);
        }
        let first = places.iter().copied().min().unwrap_or(params.len());
        let is_left = |(at, one): &(usize, &ParamType)| {
            *at > first && one.passing == Passing::Either && one.default.is_none() && !places.contains(at)
        };
        if let Some((_, left)) = params.iter().enumerate().find(is_left) {
            let text = format!(
                "`{}` stands after `{}`, which is bound by its name, so CPython takes it by name only",
                left.name, params[first].name
            );
            let help = Fix::help("write a lambda or a `def` that gives each argument its place");
            return self.fail_with(Code::InvalidArguments, span, text, help);
        }
        Ok(Aim { target: Target::Bound(func, count, places), front })
    }

    fn bound_value(&mut self, own: Option<&ParamType>, arg: ast::ExprId) -> Checked<(ExprId, Mode)> {
        let span = self.exprs[arg].span;
        let Some(own) = own.filter(|own| own.passing != Passing::Rest) else {
            return Ok((self.expr(arg)?, Mode::Read));
        };
        let value = self.expected(arg, Some(&own.kind))?;
        let got = self.of(value);
        let Some(value) = self.fitted(value, &own.kind) else {
            let text = format!("`{}` must be {}, got {got}", own.name, own.kind);
            return self.fail(Code::InvalidArgumentType, span, text);
        };
        if own.mode == Mode::Read || self.world.classes.is_shared(&own.kind) {
            return Ok((value, Mode::Read));
        }
        let text =
            format!("`{}` is changed or kept by each call, and one bound value serves all calls", own.name);
        let help = Fix::help("write a lambda or a `def` that makes a new value for each call");
        self.fail_with(Code::LentFunction, span, text, help)
    }

    fn aim_open(
        &mut self,
        func: ast::ExprId,
        (call, args): (&ast::Call, &[ast::ExprId]),
        given: Option<&FuncType>,
        span: Span,
    ) -> Checked<Option<Aim>> {
        let Some(given) = given.filter(|_| call.keywords.is_empty()) else {
            let text = "the types of this function are known only where it is called";
            let help = Fix::help("write a `def` whose parameters have types, and bind that");
            return self.fail_with(Code::LentFunction, span, text, help);
        };
        let values = self.all(args, Self::expr)?;
        let mut params: Vec<(Mode, Type)> = values.iter().map(|one| (Mode::Read, self.of(*one))).collect();
        params.extend(given.params.iter().cloned());
        let whole = FuncType { params, result: given.result.clone() };
        let Some(mut aim) = self.aimed_at(func, Some(&whole))? else {
            return Ok(None);
        };
        aim.front.extend(values.into_iter().map(|one| (one, Mode::Read)));
        Ok(Some(aim))
    }

    pub(super) fn left_params(&mut self, aim: &Aim) -> Option<Vec<ParamType>> {
        match &aim.target {
            Target::Function(_) | Target::Method(_) => {
                let func = self.function_aimed(aim)?;
                let params = self.world.func(func).params.clone()?;
                let is_gathered = params.iter().position(|one| one.passing == Passing::Rest);
                let skipped = is_gathered.map_or(aim.front.len(), |at| at.min(aim.front.len()));
                Some(params.into_iter().skip(skipped).collect())
            }
            Target::Bound(func, count, places) => {
                let params = self.world.func(*func).params.clone()?;
                let first = places.iter().copied().min().unwrap_or(params.len());
                let is_left = |(at, one): &(usize, ParamType)| {
                    *at >= *count && !places.contains(at) && (*at < first || one.passing != Passing::Either)
                };
                Some(params.into_iter().enumerate().filter(is_left).map(|(_, one)| one).collect())
            }
            _ => None,
        }
    }

    pub(super) fn called_bound(
        &mut self,
        (func, front, places): (FuncId, usize, &[usize]),
        args: Vec<ExprId>,
        span: Span,
    ) -> Checked<ExprId> {
        let result = self.result_of(func, span)?;
        let count = self.world.func(func).params.as_ref().map_or(0, Vec::len);
        let mut slots = vec![None; count];
        let (bound, rest) = args.split_at(front + places.len());
        (0..front).chain(places.iter().copied()).zip(bound).for_each(|(at, value)| slots[at] = Some(*value));
        let first = places.iter().copied().min().unwrap_or(count);
        let mut rest = rest.iter().copied();
        for slot in slots.iter_mut().take(first).filter(|slot| slot.is_none()) {
            *slot = rest.next();
        }
        if rest.next().is_some() {
            let name = self.world.func(func).name.clone();
            return self.miscounted(&name, args.len(), span);
        }
        let mut args = self.slots_filled(func, slots, span)?;
        if self.takes_self(func) && front > 0 && !self.is_free(func) {
            let own = args.remove(0);
            return self.send(func, own, args, span);
        }
        Ok(self.called((func, false), args, result, span))
    }

    pub(super) fn maker_called(
        &mut self,
        maker: Maker<'a>,
        call: &ast::Call,
        span: Span,
    ) -> Checked<Option<ExprId>> {
        if !call.keywords.is_empty() {
            return Ok(None);
        }
        let values = self.all(&call.args, Self::expr)?;
        let params = values.iter().map(|one| (Mode::Read, self.of(*one))).collect();
        let given = FuncType { params, result: Type::Unknown };
        let Some(aim) = self.aim_made(maker, Some(&given), span)? else {
            return Ok(None);
        };
        let front = aim.front.iter().map(|(one, _)| *one);
        self.aimed(&aim.target, front.chain(values).collect(), span).map(Some)
    }

    pub(crate) fn call_kept(&mut self, id: ast::ExprId, span: Span) -> Checked<Option<ExprId>> {
        let Some(Maker { unit, decl, call }) = self.binder(id) else { return Ok(None) };
        if !has(&self.world.units[unit].module.exprs, &decl.decorators, KEEPS) {
            return Ok(None);
        }
        let of = self.world.callable(FuncType { params: Vec::new(), result: Type::None })?;
        let value = self.expected(id, Some(&of))?;
        let found =
            self.world.units[unit].found.functions.iter().position(|(one, _)| std::ptr::eq(*one, decl));
        let func = self.world.plain(unit, found.ok_or(Failed)?)?;
        let call = ast::Call { callee: call.callee, args: vec![call.callee], keywords: Vec::new() };
        self.invoke(func, Sent { own: None, call: &call, made: vec![Some(value)] }, span).map(Some)
    }

    pub(crate) fn made_alone(&mut self, id: ast::ExprId, span: Span) -> Checked<Option<ExprId>> {
        let Some(maker) = self.binder(id) else { return Ok(None) };
        let name = maker.decl.name.clone();
        let Some(aim) = self.aim_made(maker, None, span)? else {
            return Ok(None);
        };
        let Some(shown) = self.shown_type(&aim, span)? else {
            return self.no_value(&name, span);
        };
        let of = self.world.callable(shown)?;
        self.expected(id, Some(&of)).map(Some)
    }
}
