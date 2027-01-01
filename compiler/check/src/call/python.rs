use types::syntax::diagnostics::{Code, Fix, Span};
use types::syntax::{self as ast, ExprKind as Ast, Literal, Name, Passing};
use types::{ExprId, ExprKind, Field, FuncId, FuncType, Handler, LocalId, Mode, ParamType};
use types::{Stmt, StmtKind, Type};

use crate::call::functions::Aim;
use crate::context::FnCx;
use crate::{Checked, Failed};
use declare::func::functions::{Adapt, CALLS, Target};
use declare::name::names::functions;
use declare::world::PROGRAM;

const ONE_BY_ONE: [&str; 3] = ["list", "dict", "set"];

struct Given {
    args: ExprId,
    span: Span,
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
        let changes = param.mode != Mode::Change || self.changing_container(&param.kind).is_some();
        changes && self.goes_out(&param.kind)
    }

    fn changing_container(&self, of: &Type) -> Option<&'static str> {
        ONE_BY_ONE.into_iter().find(|name| self.world.args_as(of, name).is_some())
    }

    fn function_aimed(&mut self, aim: &Aim) -> Option<FuncId> {
        match &aim.target {
            Target::Function(id) => Some(*id),
            Target::Method(name) => {
                let class = self.of(aim.front.first()?.0).class()?;
                self.world.method(class, name)
            }
            _ => None,
        }
    }

    pub(crate) fn outside_function(
        &mut self,
        aim: Aim,
        (name, span): (&Name, Span),
        held: impl FnOnce(&mut Self, &Aim) -> Checked<(Vec<Field>, Vec<ExprId>, Vec<bool>)>,
    ) -> Checked<Option<ExprId>> {
        let Some(id) = self.function_aimed(&aim) else {
            return Ok(None);
        };
        let result = self.result_of(id, span)?;
        let func = self.world.func(id);
        let params = func.params.clone().unwrap_or_default().split_off(aim.front.len());
        let crosses = params.iter().all(|param| self.takes_outside(param));
        if !crosses || func.is_async() || !self.goes_out(&result) {
            return Ok(None);
        }
        let of =
            self.world.callable(FuncType { params: vec![(Mode::Read, Type::Int)], result: Type::Int })?;
        for helper in [functions::OUTSIDE_CALL, functions::OUTSIDE_END] {
            let known = self.world.library(helper)?;
            self.world.at_least_checked(known);
        }
        let (fields, parts, pointed) = held(self, &aim)?;
        let adapt = Adapt { target: aim.target, pointed, is_outside: true };
        let class = self.world.closure(&of, fields, adapt, (name.clone(), span, self.id))?;
        let made = self.add(ExprKind::Make(parts), class, span);
        let call = self.add(ExprKind::Into(made), of, span);
        let about = self.text_literal(&about(name.trim_end_matches('$'), &params), span);
        self.library(functions::OUTSIDE_FUNCTION, vec![about, call], span).map(Some)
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
        let help = "give it a function whose parameters and result are numbers, texts, None, or lists, tuples, dicts and sets of them";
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
        for id in self.world.exports() {
            if !self.world.is_bare(id) {
                let sent = self.export_sent(id).ok().flatten();
                out.extend(sent.map(|made| Stmt { kind: StmtKind::Expr(made), span: self.tree[made].span }));
            }
        }
        out
    }

    fn export_sent(&mut self, id: FuncId) -> Checked<Option<ExprId>> {
        let (name, span) = (self.world.func(id).name.clone(), self.world.func(id).span);
        let aim = Aim { target: Target::Function(id), front: Vec::new() };
        let made = self.outside_function(aim, (&name, span), |cx, _| {
            let count = Field { name: "$holders".into(), kind: Type::Int };
            Ok((vec![count], vec![cx.literal_int(0, span)], Vec::new()))
        })?;
        let Some(made) = made else {
            return Ok(None);
        };
        self.world.sent.insert(id);
        let name = self.text_literal(&name, span);
        self.library(functions::OUTSIDE_OFFER, vec![name, made], span).map(Some)
    }

    fn argument_read(&mut self, given: &Given, at: usize, param: &ParamType) -> Checked<ExprId> {
        let (args, span) = (given.args, given.span);
        let at = self.literal_int(i64::try_from(at).map_err(|_| Failed)?, span);
        let got = self.library(functions::OUTSIDE_ARGUMENT, vec![args, at], span)?;
        let read = self.typed_from(got, &param.kind).ok_or(Failed)?;
        let Some(start) = &param.default else {
            return Ok(read);
        };
        let other = self.default(start, span)?;
        let other = self.fitted(other, &param.kind).ok_or(Failed)?;
        let is_held = matches!(start, types::Start::Value(_));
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

    fn called_outside(&mut self, target: &Target, mut args: Vec<ExprId>, span: Span) -> Checked<ExprId> {
        match target {
            Target::Function(id) => {
                let result = self.result_of(*id, span)?;
                Ok(self.called((*id, false), args, result, span))
            }
            Target::Method(name) => {
                let own = args.remove(0);
                let class = self.of(own).class().ok_or(Failed)?;
                let id = self.world.method(class, name).ok_or(Failed)?;
                self.send(id, own, args, span)
            }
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
        let id = match &adapt.target {
            Target::Function(id) => *id,
            target => {
                let own = *args.first().ok_or(Failed)?;
                let aim = Aim { target: target.clone(), front: vec![(own, Mode::Read)] };
                self.function_aimed(&aim).ok_or(Failed)?
            }
        };
        let params = self.world.func(id).params.clone().unwrap_or_default();
        let given = *self.names.get("a0").ok_or(Failed)?;
        let given = Given { args: self.local_read(given, span), span };
        let (mut out, mut changed) = (Vec::new(), Vec::new());
        for (at, param) in params.iter().skip(front).enumerate() {
            let value = self.argument_read(&given, at, param)?;
            let (local, read) = self.kept(value);
            out.push(StmtKind::Set(local, value));
            if param.mode == Mode::Change {
                changed.push((at, local));
            }
            args.push(read);
        }
        let made = self.called_outside(&adapt.target, args, span)?;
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
        let shown = self.package_shown(answer).ok_or(Failed)?;
        let gives = self.library(functions::OUTSIDE_RESULT, vec![shown], span)?;
        out.push(StmtKind::Return(Some(gives)));
        Ok(out)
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
