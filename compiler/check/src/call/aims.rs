use resolve::Bound;
use types::syntax::diagnostics::{Code, Fix, Span, large};
use types::syntax::{self as ast, ExprKind as Ast, Name};
use types::{ClassId, FuncType, Mode, ParamType, Type};

use crate::call::functions::Aim;
use crate::context::FnCx;
use crate::{Checked, Failed};
use declare::func::functions::Target;
use declare::func::nested::Nested;
use declare::name::builtins::builtin;

impl<'a> FnCx<'_, 'a> {
    pub(crate) fn aimed_at(&mut self, id: ast::ExprId, given: Option<&FuncType>) -> Checked<Option<Aim>> {
        let exprs = self.exprs;
        let span = exprs[id].span;
        match &exprs[id].kind {
            Ast::Lambda(decl) => {
                let nested = Nested { decl, span, owner: self.id };
                self.aim_inside(&nested, given, span).map(Some)
            }
            Ast::Name(name) => {
                if let Some(nested) = self.nested_named(name) {
                    return self.aim_inside(&nested, None, span).map(Some);
                }
                if self.is_variable(name) { Ok(None) } else { self.aim_name(name, given, span) }
            }
            Ast::Attribute(of, name) => match self.of_module(*of, name) {
                Some(found @ (_, Bound::Function(_) | Bound::Class(_))) => {
                    self.aim_at((name, Some(found)), given, span)
                }
                _ => self.aim_method(*of, name, span),
            },
            Ast::Call(_) => match self.binder(id) {
                Some(maker) => self.aim_made(maker, given, span),
                None => Ok(None),
            },
            _ => Ok(None),
        }
    }

    fn aim_inside(&mut self, nested: &Nested<'a>, given: Option<&FuncType>, span: Span) -> Checked<Aim> {
        let func = self.nested_function(nested, given)?;
        let front = self.captured_by(func, span)?;
        Ok(Aim { target: Target::Function(func), front })
    }

    fn aim_name(&mut self, name: &Name, given: Option<&FuncType>, span: Span) -> Checked<Option<Aim>> {
        let bound = self.world.bound(self.scope.unit, name);
        self.aim_at((name, bound), given, span)
    }

    fn aim_at(
        &mut self,
        (name, bound): (&Name, Option<(usize, Bound)>),
        given: Option<&FuncType>,
        span: Span,
    ) -> Checked<Option<Aim>> {
        let target = match bound {
            Some((unit, Bound::Function(at))) if self.has_mark((unit, at), "property") => return Ok(None),
            Some((unit, Bound::Function(at))) => {
                if self.world.is_generic(unit, self.world.units[unit].found.functions[at].0) {
                    if let Some(args) = given.and_then(|given| self.world.told_by_place((unit, at), given)) {
                        let func = self.world.instance(unit, at, args)?;
                        return Ok(Some(Aim { target: Target::Function(func), front: Vec::new() }));
                    }
                    let text = format!(
                        "`{name}` is generic, so typethon compiles a copy only for the types a call passes"
                    );
                    let fix = Fix::help(format!("pass a lambda that calls it, as `lambda x: {name}(x)`"));
                    return self.fail_with(Code::LentFunction, span, text, fix);
                }
                Target::Function(self.world.plain(unit, at)?)
            }
            Some((unit, Bound::Class(at))) => {
                self.class_aimed(self.world.units[unit].classes + at, given.map(|given| &given.result))
            }
            Some(_) => return Ok(None),
            None => match builtin(name) {
                Some(known) => Target::Builtin(known, name.clone()),
                None => return Ok(None),
            },
        };
        Ok(Some(Aim { target, front: Vec::new() }))
    }

    fn class_aimed(&self, decl: usize, wanted: Option<&Type>) -> Target {
        let known = wanted.iter().flat_map(|wanted| wanted.members()).filter_map(Type::class);
        let is_filled = |id: &ClassId| {
            let info = &self.world.infos[large(id.0)];
            info.decl == decl && !info.args.is_empty()
        };
        { known }.find(is_filled).map_or(Target::Class(decl), Target::Filled)
    }

    fn aim_method(&mut self, of: ast::ExprId, name: &Name, span: Span) -> Checked<Option<Aim>> {
        if let Ast::Name(class) = &self.exprs[of].kind {
            if self.is_builtin(of, class) && Type::named(class).is_some() {
                return Ok(Some(Aim { target: Target::Method(name.clone()), front: Vec::new() }));
            }
            if let Some(id) = self.class_called(class) {
                let aim = self.aim_unbound(id, name);
                let is_method = aim.as_ref().is_some_and(|aim| matches!(aim.target, Target::Method(_)));
                if let Some(below) = self.world.overrider(id, name).filter(|_| is_method) {
                    let (own, below) = (&self.world.classes[id].name, &self.world.classes[below].name);
                    let text = format!(
                        "`{own}.{name}` is not a value where it may take a `{below}`, whose own `{name}` CPython would not run"
                    );
                    let help = Fix::help(format!(
                        "write a lambda that calls `{name}` on the object, to run the method of its own class"
                    ));
                    return self.fail_with(Code::InvalidCall, span, text, help);
                }
                return Ok(aim);
            }
        }
        self.aim_bound(of, name)
    }

    fn aim_unbound(&mut self, id: ClassId, name: &Name) -> Option<Aim> {
        let func = self.world.method(id, name)?;
        let target = if self.is_free(func) { Target::Function(func) } else { Target::Method(name.clone()) };
        Some(Aim { target, front: Vec::new() })
    }

    fn aim_bound(&mut self, of: ast::ExprId, name: &Name) -> Checked<Option<Aim>> {
        let target = Target::Method(name.clone());
        let made = self.expr(of)?;
        let kind = self.of(made);
        if matches!(kind, Type::Str | Type::Int | Type::Float) {
            return Ok(Some(Aim { target, front: vec![(made, Mode::Read)] }));
        }
        let counted = Name::from(format!("{name}__1"));
        let known = [name, &counted].into_iter().find_map(|name| {
            let func = kind.class().and_then(|class| self.world.method(class, name))?;
            Some((Target::Method(name.clone()), func))
        });
        let Some((target, func)) = known else {
            return Ok(None);
        };
        let exprs = &self.world.units[self.world.func(func).scope.unit].module.exprs;
        if self.world.func(func).has(exprs, "property") {
            return Ok(None);
        }
        let params = self.world.func(func).params.clone().ok_or(Failed)?;
        let mode = params.first().map_or(Mode::Read, |own| own.mode);
        if mode == Mode::Change {
            self.changeable(made)?;
        }
        Ok(Some(Aim { target, front: vec![(made, mode)] }))
    }

    pub(super) fn shown_type(&mut self, aim: &Aim, span: Span) -> Checked<Option<FuncType>> {
        let Some(func) = self.function_aimed(aim) else {
            return Ok(None);
        };
        let result = declare::kind::kinds::boxed(&self.result_of(func, span)?);
        let own = self
            .left_params(aim)
            .ok_or(Failed)?
            .into_iter()
            .filter(|param| param.default.is_none() && !is_gathered(param));
        Ok(Some(FuncType { params: own.map(|param| (param.mode, param.kind)).collect(), result }))
    }

    pub(super) fn keeps_unchanged(
        &mut self,
        aim: &Aim,
        func: &FuncType,
        (id, lends): (ast::ExprId, bool),
    ) -> Checked<()> {
        let changed = aim.front.iter().find(|(_, mode)| *mode == Mode::Change);
        let Some((value, _)) = changed.filter(|_| !lends && self.world.waits(&func.result)) else {
            return Ok(());
        };
        let shown = self.world.text(self.scope.unit, id);
        let name = self.shown_read(*value);
        let text = format!(
            "`{shown}` is kept and changes `{name}`, and two of its coroutines that wait at once would both hold `{name}` to change it"
        );
        let help =
            Fix::help(format!("move `{name}` to the top of the file, as tasks share module values only"));
        self.fail_with(Code::SharedReference, self.exprs[id].span, text, help)
    }

    fn places_of(&self, own: &[ParamType], count: usize) -> Vec<ParamType> {
        let by_place = own.iter().take_while(|param| !is_gathered(param) && !is_by_name(param)).cloned();
        let mut places: Vec<ParamType> = by_place.collect();
        if let Some(rest) = own.iter().find(|param| param.passing == ast::Passing::Rest) {
            let kind = self.world.many_of(&rest.kind).unwrap_or(Type::Unknown);
            places.resize(places.len().max(count), ParamType { kind, ..rest.clone() });
        }
        places
    }

    fn gives_as(&self, got: &Type, wanted: &Type) -> bool {
        match (self.world.iterated(got), self.world.iterated(wanted)) {
            (Some((Type::None, got)), Some((Type::None, wanted))) => {
                wanted == Type::None || self.world.fits(&got, &wanted)
            }
            (Some((Type::None, _)), None) => false,
            _ => *wanted == Type::None || self.world.fits(got, wanted),
        }
    }

    fn fits_func(&self, own: &[ParamType], got: &FuncType, wanted: &FuncType) -> bool {
        let takes = |(given, param): (&(Mode, Type), &ParamType)| {
            let is_kept = param.mode == Mode::Keep && self.world.classes.is_shared(&param.kind);
            let is_same = param.mode == Mode::Read || param.mode == given.0 || is_kept;
            is_same && self.world.fits(&given.1, &param.kind)
        };
        let places = self.places_of(own, wanted.params.len());
        let is_long = wanted.params.len() >= got.params.len() && wanted.params.len() <= places.len();
        let gives = self.gives_as(&got.result, &wanted.result);
        is_long && gives && wanted.params.iter().zip(&places).all(takes)
    }

    pub(super) fn fits_place(&mut self, aim: &Aim, wanted: &FuncType, id: ast::ExprId) -> Checked<()> {
        let span = self.exprs[id].span;
        let Some(got) = self.shown_type(aim, span)? else {
            return Ok(());
        };
        let (Target::Function(func) | Target::Bound(func, ..)) = aim.target else {
            return Ok(());
        };
        let own = self.left_params(aim).unwrap_or_default();
        let shown = self.world.text(self.scope.unit, id).to_owned();
        if let Some(only) = own.iter().find(|p| p.passing == ast::Passing::Keyword && p.default.is_none()) {
            let text = format!(
                "`{shown}` cannot be passed as a function value: its parameter `{}` is keyword-only",
                only.name
            );
            let fix = Fix::help("a `Callable[...]` passes each argument by position");
            return self.fail_with(Code::LentFunction, span, text, fix);
        }
        if self.fits_func(&own, &got, wanted) || self.is_open_type(&wanted.result) {
            return Ok(());
        }
        if self.world.func(func).is_broken {
            return Err(Failed);
        }
        let text = format!("`{shown}` is {got}, but this parameter takes {wanted}");
        let is_async = self.world.func(func).decl.is_some_and(|decl| decl.is_async);
        if is_async && wanted.result.class().is_none() {
            let help = "an `async def` gives its result once it is awaited: take `Callable[..., Awaitable[T]]`, with `T` for that result";
            return self.fail_with(Code::InvalidArgumentType, span, text, Fix::help(help));
        }
        self.fail(Code::InvalidArgumentType, span, text)
    }
}

fn strongest(one: Mode, other: Mode) -> Option<Mode> {
    match (one, other) {
        (Mode::Read, mode) | (mode, Mode::Read) => Some(mode),
        _ => (one == other).then_some(one),
    }
}

fn joined(one: FuncType, other: &FuncType) -> Option<FuncType> {
    let is_same = one.result == other.result && one.params.len() == other.params.len();
    let pairs = one.params.into_iter().zip(&other.params);
    let params = pairs.map(|((mode, of), (also, kind))| {
        strongest(mode, *also).filter(|_| of == *kind).map(|mode| (mode, of))
    });
    let params = params.collect::<Option<Vec<_>>>()?;
    is_same.then_some(FuncType { params, result: one.result })
}

impl FnCx<'_, '_> {
    pub(crate) fn held_functions(&mut self, rows: &[Vec<ast::ExprId>]) -> Checked<Option<Vec<Type>>> {
        let mut made: Option<FuncType> = None;
        let mut keys = Vec::new();
        for row in rows {
            let [before @ .., last] = row.as_slice() else { return Ok(None) };
            for key in before {
                let Ast::Literal(key) = &self.exprs[*key].kind else { return Ok(None) };
                keys.push(declare::func::signatures::literal_type(key));
            }
            let Some(own) = self.function_shown(*last)? else { return Ok(None) };
            let Some(next) = made.map_or(Some(own.clone()), |made| joined(made, &own)) else {
                return Ok(None);
            };
            made = Some(next);
        }
        let Some(func) = made.filter(|_| keys.windows(2).all(|pair| pair[0] == pair[1])) else {
            return Ok(None);
        };
        let of = self.world.callable(func)?;
        Ok(Some(keys.into_iter().take(1).chain([of]).collect()))
    }

    fn function_shown(&mut self, id: ast::ExprId) -> Checked<Option<FuncType>> {
        let is_written = match &self.exprs[id].kind {
            Ast::Name(name) => {
                let is_function =
                    matches!(self.world.bound(self.scope.unit, name), Some((_, Bound::Function(_))));
                is_function && !self.is_variable(name) && self.nested_named(name).is_none()
            }
            Ast::Attribute(of, name) => matches!(self.of_module(*of, name), Some((_, Bound::Function(_)))),
            _ => false,
        };
        if !is_written {
            return Ok(None);
        }
        let Some(aim) = self.aimed_at(id, None)? else { return Ok(None) };
        self.shown_type(&aim, self.exprs[id].span)
    }
}

fn is_gathered(param: &ParamType) -> bool {
    matches!(param.passing, ast::Passing::Rest | ast::Passing::Named)
}

pub(super) fn is_by_name(param: &ParamType) -> bool {
    param.passing == ast::Passing::Keyword
}
