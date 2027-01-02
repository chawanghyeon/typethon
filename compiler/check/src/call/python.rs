use types::syntax::diagnostics::{Code, Fix, Span};
use types::syntax::{self as ast, ExprKind as Ast, Literal, Name, Passing};
use types::{ExprId, ExprKind, Field, FuncId, FuncType, Handler, LocalId, Mode, ParamType};
use types::{Stmt, StmtKind, Type};

use crate::call::functions::Aim;
use crate::call::objects::Sends;
use crate::context::FnCx;
use crate::expr::displays::Step;
use crate::{Checked, Failed};
use declare::func::functions::{Adapt, CALLS, Target, param};
use declare::name::names::functions;
use declare::world::PROGRAM;

const ONE_BY_ONE: [&str; 3] = ["list", "dict", "set"];

type Held = (Vec<Field>, Vec<ExprId>, Vec<bool>);

pub(super) struct Given {
    args: ExprId,
    pub(super) span: Span,
}

pub(super) struct Called {
    params: Vec<ParamType>,
    pub(super) result: Type,
    pub(super) waits: bool,
}

fn about(name: &str, params: &[ParamType]) -> String {
    let mut text = name.to_owned();
    for param in params {
        let passing = match param.passing {
            Passing::Position => 0,
            Passing::Either => 1,
            Passing::Keyword => 2,
            Passing::Rest => 3,
            Passing::Named => 4,
        };
        let default = u8::from(param.default.is_some());
        text.push_str(&format!("\n{passing}{default}{}", param.name));
    }
    text
}

impl FnCx<'_, '_> {
    fn takes_outside(&self, param: &ParamType) -> bool {
        let holds_none = |of: &Type| self.world.classes.is_shared(of);
        let is_held = self.changing_container(&param.kind).is_some_and(|name| {
            self.world.args_as(&param.kind, name).is_some_and(|args| args.iter().all(holds_none))
        });
        let is_object = self.object_type(&param.kind).is_some() && param.default.is_none();
        (param.mode != Mode::Change || is_held || is_object) && self.goes_out(&param.kind)
    }

    pub(super) fn changing_container(&self, of: &Type) -> Option<&'static str> {
        ONE_BY_ONE.into_iter().find(|name| self.world.args_as(of, name).is_some())
    }

    pub(super) fn function_aimed(&mut self, aim: &Aim) -> Option<FuncId> {
        match &aim.target {
            Target::Function(id) | Target::Bound(id, ..) => Some(*id),
            Target::Method(name) => {
                let class = self.of(aim.front.first()?.0).class()?;
                self.world.method(class, name)
            }
            _ => None,
        }
    }

    fn called_as(&mut self, aim: &Aim, span: Span) -> Checked<Option<Called>> {
        let package = param("self", self.package_type()?, Mode::Read);
        Ok(match &aim.target {
            Target::Start(class) => {
                let params = self.object_params(*class).ok_or(Failed)?;
                let params = std::iter::once(package).chain(params).collect();
                Some(Called { params, result: Type::None, waits: false })
            }
            Target::Field(class, at, writes) => {
                let mode = if *writes { Mode::Change } else { Mode::Read };
                let kind = self.world.classes[*class].fields[*at].kind.clone();
                let mut params = vec![param("self", self.world.type_of(*class), mode)];
                params.extend(writes.then(|| param("value", kind.clone(), Mode::Keep)));
                let result = if *writes { Type::None } else { kind };
                Some(Called { params, result, waits: false })
            }
            _ => {
                let Some(id) = self.function_aimed(aim) else {
                    return Ok(None);
                };
                let result = self.result_of(id, span)?;
                let func = self.world.func(id);
                let (mut params, waits) = (func.params.clone().unwrap_or_default(), func.is_async());
                if let Some(own) = params.first_mut()
                    && let Some(class) = own.kind.class().filter(|_| self.is_sent_whole(&own.kind))
                {
                    own.kind = self.world.type_of(class);
                }
                Some(Called { params, result, waits })
            }
        })
    }

    pub(super) fn outside_plain(&mut self, aim: Aim, (name, span): (&Name, Span)) -> Checked<Option<ExprId>> {
        self.outside_function(aim, (name, span), |cx, _| {
            let count = Field { name: "$holders".into(), kind: Type::Int };
            Ok((vec![count], vec![cx.literal_int(0, span)], Vec::new()))
        })
    }

    pub(super) fn calls_kept(&mut self) -> Checked<()> {
        for helper in [functions::OUTSIDE_CALL, functions::OUTSIDE_END, functions::OUTSIDE_LEFT] {
            let known = self.world.library(helper)?;
            self.world.at_least_checked(known);
        }
        Ok(())
    }

    fn entries_kept(&mut self) -> Checked<()> {
        let starts = self.world.starts_coroutines();
        if starts {
            self.frames_kept()?;
        }
        if starts || self.world.sends_chains() { self.calls_kept() } else { Ok(()) }
    }

    pub(crate) fn outside_function(
        &mut self,
        aim: Aim,
        (name, span): (&Name, Span),
        held: impl FnOnce(&mut Self, &Aim) -> Checked<Held>,
    ) -> Checked<Option<ExprId>> {
        let Some(mut called) = self.called_as(&aim, span)? else {
            return Ok(None);
        };
        let params = called.params.split_off(aim.front.len());
        let crosses = params.iter().all(|param| self.takes_outside(param));
        let gives_items = self.gives_items(&params, &called);
        if !crosses || !(gives_items || self.goes_out(&called.result)) {
            return Ok(None);
        }
        let (helper, result) = if gives_items {
            (functions::OUTSIDE_FRAMES, self.frames_kept()?)
        } else {
            (functions::OUTSIDE_FUNCTION, Type::Int)
        };
        let of = self.world.callable(FuncType { params: vec![(Mode::Read, Type::Int)], result })?;
        self.calls_kept()?;
        let (fields, parts, pointed) = held(self, &aim)?;
        let adapt = Adapt { target: aim.target, pointed, is_outside: true };
        let class = self.world.closure(&of, fields, adapt, (name.clone(), span, self.id))?;
        let made = self.add(ExprKind::Make(parts), class, span);
        let call = self.add(ExprKind::Into(made), of, span);
        let about = self.text_literal(&about(name.trim_end_matches('$'), &params), span);
        let mut args = vec![about, call];
        if gives_items {
            args.push(self.literal(&Literal::Bool(called.waits), span)?);
        }
        self.library(helper, args, span).map(Some)
    }

    pub(crate) fn function_given(&mut self, id: ast::ExprId) -> Checked<Option<ExprId>> {
        let exprs = self.exprs;
        let span = exprs[id].span;
        let (name, given) = match &exprs[id].kind {
            Ast::Lambda(func) => {
                let object = self.package_type()?;
                let params = vec![(Mode::Read, object); func.params.len()];
                (Name::from("<lambda>"), Some(FuncType { params, result: Type::Unknown }))
            }
            Ast::Name(name) => (name.clone(), None),
            Ast::Attribute(_, name) if !self.is_outside(id) => (name.clone(), None),
            _ => return Ok(None),
        };
        let Some(aim) = self.aimed_at(id, given.as_ref())? else {
            return Ok(None);
        };
        if let Target::Builtin(_, name) = &aim.target {
            return self.pythons_own(name, span).map(Some);
        }
        let func = self.function_aimed(&aim);
        if let Some(made) =
            self.outside_function(aim, (&name, span), |cx, aim| cx.parts_held(aim, id, false))?
        {
            return match func {
                Some(func) => self.shell_around(made, func, &name, span).map(Some),
                None => Ok(Some(made)),
            };
        }
        let shown = self.world.text(self.scope.unit, id);
        let text = format!("a Python package cannot be given `{shown}`, because Python would call it");
        let help = "give it a function whose parameters and result are numbers, texts, None, objects of plain classes, or lists, tuples, dicts and sets of them";
        self.fail_with(Code::LentFunction, span, text, Fix::help(help))
    }

    pub(crate) fn callable_given(&mut self, made: ExprId) -> Checked<Option<ExprId>> {
        let (of, span) = (self.of(made), self.tree[made].span);
        let aim = Aim { target: Target::Method(CALLS.into()), front: vec![(made, Mode::Read)] };
        self.outside_function(aim, (&"function".into(), span), |cx, _| {
            let held = [("$holders", Type::Int), ("c0", of)];
            let fields = held.map(|(name, kind)| Field { name: name.into(), kind });
            Ok((fields.to_vec(), vec![cx.literal_int(0, span), made], vec![false]))
        })
    }

    pub(crate) fn function_goes(&self, func: &FuncType) -> bool {
        func.params.iter().all(|(mode, of)| *mode != Mode::Change && self.goes_out(of))
            && self.goes_out(&func.result)
    }

    pub(crate) fn callable_read(&mut self, (made, shown): (ExprId, ExprId), of: &Type) -> Checked<ExprId> {
        let span = self.tree[made].span;
        let held = self.library(functions::PACKAGE_CALLABLE, vec![made, shown], span)?;
        let fields = [("$holders", Type::Int), ("c0", self.of(held))];
        let fields = fields.map(|(name, kind)| Field { name: name.into(), kind }).to_vec();
        let adapt = Adapt { target: Target::Package, pointed: vec![false], is_outside: false };
        let class = self.world.closure(of, fields, adapt, ("function".into(), span, self.id))?;
        let none = self.literal_int(0, span);
        let made = self.add(ExprKind::Make(vec![none, held]), class, span);
        Ok(self.add(ExprKind::Into(made), of.clone(), span))
    }

    pub(super) fn pythons_called(&mut self, mut args: Vec<ExprId>, span: Span) -> Checked<ExprId> {
        let result = self.world.func(self.id).result.clone().ok_or(Failed)?;
        let own = args.remove(0);
        let mut steps = Vec::new();
        for arg in args {
            steps.push(Step::of(self.package_shown(arg).ok_or(Failed)?));
        }
        let list = self.packages_listed(steps, span)?;
        let names = self.text_literal("", span);
        let made = self.library(functions::PACKAGE_CALL, vec![own, list, names], span)?;
        self.typed_from(made, &result).ok_or(Failed)
    }

    pub(crate) fn value_offered(&mut self, at: usize) -> Option<Stmt> {
        let value = &self.world.values[at];
        let of = value.kind.clone().filter(|of| self.is_package(of))?;
        let written = &self.world.units[value.unit].found.values[value.at];
        let (name, span) = (written.name.clone(), self.exprs[written.written].span);
        if !self.world.is_offered(&name) {
            return None;
        }
        let read = self.add(ExprKind::Global(at), of, span);
        let name = self.text_literal(&name, span);
        let made = self.library(functions::OUTSIDE_OFFER, vec![name, read], span).ok()?;
        Some(Stmt { kind: StmtKind::Expr(made), span })
    }

    pub(crate) fn exports_sent(&mut self) -> Vec<Stmt> {
        let mut out = Vec::new();
        if self.world.input.is_program {
            return out;
        }
        self.scope.unit = PROGRAM;
        if self.entries_kept().is_err() {
            return out;
        }
        for id in self.world.exports() {
            if !self.world.is_bare(id) {
                let sent = self.export_sent(id).ok().flatten();
                out.extend(sent.map(|made| Stmt { kind: StmtKind::Expr(made), span: self.tree[made].span }));
            }
        }
        let span = self.world.input.program.span.at_start();
        let errors = self.sent_errors().into_iter();
        let errors = errors.filter(|(name, class)| self.is_own(*class) && self.world.is_offered(name));
        let errors: Vec<_> = errors.collect();
        for (name, class) in self.world.exported_classes().into_iter().chain(errors) {
            let made = self.object_class(class, span).and_then(|made| {
                let name = self.text_literal(&name, span);
                self.library(functions::OUTSIDE_OFFER, vec![name, made], span)
            });
            out.extend(made.ok().map(|made| Stmt { kind: StmtKind::Expr(made), span }));
        }
        out
    }

    fn export_sent(&mut self, id: FuncId) -> Checked<Option<ExprId>> {
        let (name, span) = (self.world.func(id).name.clone(), self.world.func(id).span);
        let aim = Aim { target: Target::Function(id), front: Vec::new() };
        let made = self.outside_plain(aim, (&name, span))?;
        let Some(made) = made else {
            return Ok(None);
        };
        self.world.sent.insert(id);
        let name = self.text_literal(&name, span);
        self.library(functions::OUTSIDE_OFFER, vec![name, made], span).map(Some)
    }

    pub(super) fn argument_got(&mut self, given: &Given, at: usize) -> Checked<ExprId> {
        let at = self.literal_int(i64::try_from(at).map_err(|_| Failed)?, given.span);
        self.library(functions::OUTSIDE_ARGUMENT, vec![given.args, at], given.span)
    }

    fn argument_read(
        &mut self,
        given: &Given,
        (at, param): (usize, &ParamType),
        target: &Target,
    ) -> Checked<ExprId> {
        let (args, span) = (given.args, given.span);
        let got = self.argument_got(given, at)?;
        let at = self.literal_int(i64::try_from(at).map_err(|_| Failed)?, span);
        let read = self.typed_from(got, &param.kind).ok_or(Failed)?;
        let Some(start) = &param.default else {
            return Ok(read);
        };
        let told = match target {
            Target::Start(class) => self.object_default(*class, &param.name)?,
            _ => None,
        };
        let is_made = told.is_some();
        let other = match told {
            Some(other) => other,
            None => self.default_for(param, span)?,
        };
        let other = self.fitted(other, &param.kind).ok_or(Failed)?;
        let is_held = !is_made && matches!(start, types::Start::Value(_));
        let other = if is_held { self.copied(other, span) } else { other };
        let is_absent = self.library(functions::OUTSIDE_ABSENT, vec![args, at], span)?;
        Ok(self.add(ExprKind::Choice(is_absent, other, read), param.kind.clone(), span))
    }

    fn written_back(&mut self, given: &Given, held: &[(usize, LocalId)]) -> Checked<Vec<StmtKind>> {
        let mut out = Vec::new();
        for (at, local) in held {
            let read = self.local_read(*local, given.span);
            let is_list = self.changing_container(&self.of(read)) == Some("list");
            let now = self.package_shown(read).ok_or(Failed)?;
            let at = self.literal_int(i64::try_from(*at).map_err(|_| Failed)?, given.span);
            let helper = if is_list { functions::OUTSIDE_BACK_LIST } else { functions::OUTSIDE_BACK_OTHER };
            let done = self.library(helper, vec![given.args, at, now], given.span)?;
            out.push(StmtKind::Expr(done));
        }
        Ok(out)
    }

    fn is_sent_whole(&self, of: &Type) -> bool {
        matches!(of, Type::Bare(..)) || self.error_goes(of)
    }

    fn is_sent_to(&self, id: FuncId, own: ExprId) -> bool {
        let takes = self.world.func(id).params.as_ref().and_then(|params| params.first());
        self.error_goes(&self.of(own)) && takes.is_some_and(|one| one.kind != self.of(own))
    }

    fn called_outside(&mut self, target: &Target, mut args: Vec<ExprId>, span: Span) -> Checked<ExprId> {
        match target {
            Target::Function(id) => {
                if let Some(own) = args.first().copied().filter(|own| self.is_sent_to(*id, *own)) {
                    args.remove(0);
                    return self.send(*id, own, args, span);
                }
                let result = self.result_of(*id, span)?;
                let first = self.world.func(*id).params.as_ref().and_then(|params| params.first());
                if let (Some(own), Some(Type::Bare(..))) = (args.first_mut(), first.map(|one| &one.kind)) {
                    let of = first.map_or(Type::Unknown, |one| one.kind.clone());
                    *own = self.seen_as(*own, of);
                }
                Ok(self.called((*id, false), args, result, span))
            }
            Target::Method(name) => {
                let own = args.remove(0);
                let class = self.of(own).class().ok_or(Failed)?;
                let id = self.world.method(class, name).ok_or(Failed)?;
                self.send(id, own, args, span)
            }
            Target::Start(class) => self.object_started(*class, args, span),
            Target::Field(_, at, writes) => self.object_field((*at, *writes), &args, span),
            _ => Err(Failed),
        }
    }

    pub(super) fn outside_body(&mut self, adapt: &Adapt, span: Span) -> Checked<Vec<StmtKind>> {
        let own = *self.names.get("self").ok_or(Failed)?;
        let own = self.local_read(own, span);
        let mut args = Vec::new();
        for (at, points) in adapt.pointed.iter().enumerate() {
            args.push(self.part_held(own, at + 1, *points, span)?.0);
        }
        let front = args.len();
        let held = args.iter().map(|own| (*own, Mode::Read)).collect();
        let aim = Aim { target: adapt.target.clone(), front: held };
        let params = self.called_as(&aim, span)?.ok_or(Failed)?.params;
        let given = *self.names.get("a0").ok_or(Failed)?;
        let given = Given { args: self.local_read(given, span), span };
        let (mut out, mut changed) = (Vec::new(), Vec::new());
        for (at, param) in params.iter().skip(front).enumerate() {
            if let Some(lent) = self.object_args(&given, (at, param), &mut out)? {
                args.push(lent);
                continue;
            }
            let value = self.argument_read(&given, (at, param), &adapt.target)?;
            let (local, read) = self.kept(value);
            out.push(StmtKind::Set(local, value));
            if param.mode == Mode::Change {
                changed.push((at, local));
            }
            args.push(read);
        }
        let made = self.called_outside(&adapt.target, args, span)?;
        if self.yields.is_some() {
            out.extend(self.frame_body(made, span)?);
            return Ok(out);
        }
        let (call, answer) = if self.of(made) == Type::None {
            (StmtKind::Expr(made), self.literal(&Literal::None, span)?)
        } else {
            let (local, read) = self.lent(made);
            (self.starts(local, made), read)
        };
        if changed.is_empty() {
            out.push(call);
        } else {
            out.extend(self.kept_apart(call, &given, &changed)?);
        }
        let is_field = matches!(adapt.target, Target::Field(..));
        let shown = self.answer_shown(answer, (made, is_field)).ok_or(Failed)?;
        let gives = self.library(functions::OUTSIDE_RESULT, vec![shown], span)?;
        out.push(StmtKind::Return(Some(gives)));
        Ok(out)
    }

    pub(super) fn answer_shown(
        &mut self,
        answer: ExprId,
        (made, is_field): (ExprId, bool),
    ) -> Option<ExprId> {
        let Some(of) = self.object_type(&self.of(made)) else {
            return self.package_shown(answer);
        };
        let is_lent = is_field || self.of(made).lent().is_some();
        let is_part = is_lent && !self.world.classes.is_shared(&of);
        self.object_given(answer, if is_lent { Sends::Part(is_part) } else { Sends::Whole })
    }

    fn kept_apart(
        &mut self,
        call: StmtKind,
        given: &Given,
        changed: &[(usize, LocalId)],
    ) -> Checked<Vec<StmtKind>> {
        let span = given.span;
        let base = self.error_class()?;
        let caught = self.hidden(self.world.type_of(base), span);
        let placed = |all: Vec<StmtKind>| all.into_iter().map(|kind| Stmt { kind, span });
        let mut body: Vec<Stmt> = placed(self.written_back(given, changed)?).collect();
        body.push(Stmt { kind: StmtKind::RaiseAgain(caught), span });
        let handlers = vec![Handler { classes: vec![base], caught, body }];
        let tried = StmtKind::Try(placed(vec![call]).collect(), handlers, Vec::new());
        let mut out = vec![tried];
        out.extend(self.written_back(given, changed)?);
        Ok(out)
    }
}
