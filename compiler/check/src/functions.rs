use std::sync::Arc;

use resolve::Bound;
use types::syntax::diagnostics::{Code, Fix, Span, large, small};
use types::syntax::{self as ast, ExprKind as Ast, Name};
use types::{
    Class, ClassId, ExprId, ExprKind, Field, FuncId, FuncType, LocalId, Mode, ParamType, Stmt, StmtKind, Type,
};

use crate::aims::is_by_name;
use crate::builtins::Builtin;
use crate::classes::ClassInfo;
use crate::context::FnCx;
use crate::displays::Step;
use crate::funcs::{Derive, Func, Key, Scope};
use crate::nested::LAMBDA;
use crate::world::World;
use crate::{Checked, Failed};

pub(crate) const CALLS: &str = "__call__";

#[derive(Clone)]
pub(crate) enum Target {
    Function(FuncId),
    Class(usize),
    Builtin(Builtin, Name),
    Method(Name),
}

#[derive(Clone)]
pub(crate) struct Aim {
    pub(crate) target: Target,
    pub(crate) front: Vec<(ExprId, Mode)>,
}

#[derive(Clone)]
pub(crate) struct Adapt {
    target: Target,
    pointed: Vec<bool>,
}

fn param(name: &str, kind: Type, mode: Mode) -> ParamType {
    ParamType { name: name.into(), kind, mode, passing: ast::Passing::Position, default: None }
}

impl World<'_> {
    pub(crate) fn func_type(&self, of: &Type) -> Option<Arc<FuncType>> {
        match self.infos[large(of.class()?.0)].args.as_slice() {
            [Type::Func(func)] => Some(func.clone()),
            _ => None,
        }
    }

    pub(crate) fn callable(&mut self, func: FuncType) -> Checked<Type> {
        let decl = self.library_class("Callable").ok_or(Failed)?;
        let of = self.class_type(decl, vec![Type::Func(func.into())]);
        let id = of.class().ok_or(Failed)?;
        if self.infos[large(id.0)].calls.is_none() {
            let calls = self.derived(Derive::Call, &of);
            self.infos[large(id.0)].calls = Some(calls);
        }
        Ok(of)
    }

    pub(crate) fn call_params(&self, own: Type, of: &Type) -> (Vec<ParamType>, Type) {
        let mut params = vec![param("self", own, Mode::Read)];
        let Some(func) = self.func_type(of) else {
            return (params, Type::Unknown);
        };
        for (at, (mode, kind)) in func.params.iter().enumerate() {
            params.push(param(&format!("a{at}"), kind.clone(), *mode));
        }
        (params, func.result.clone())
    }

    fn closure(
        &mut self,
        of: &Type,
        fields: Vec<Field>,
        adapt: Adapt,
        at: (Name, Span, FuncId),
    ) -> Checked<Type> {
        let id = ClassId(small(self.infos.len()));
        let shown = Name::from(of.to_string());
        let decl = self.library_class("Closure").ok_or(Failed)?;
        let func = self.func_type(of).ok_or(Failed)?;
        let borrows = fields.iter().any(|field| self.classes.borrows(&field.kind));
        let (name, base) = (shown.clone(), of.class());
        self.classes.0.push(Class {
            name,
            fields,
            base,
            borrows,
            is_shared: true,
            counts: Some(0),
            ..Class::default()
        });
        let args = vec![Type::Func(func)];
        let info = ClassInfo {
            decl,
            args,
            shown: shown.clone(),
            data: None,
            rules: Vec::new(),
            calls: None,
            members: None,
        };
        self.infos.push(info);
        let own = Type::Class(id, shown);
        let mut made = Func::new(Scope { unit: 1, ..Scope::default() }, at.0, at.1);
        let (params, result) = self.call_params(own.clone(), of);
        (made.params, made.result) = (Some(params), Some(result));
        made.adapts = Some(adapt);
        let calls = self.push(Key::Adapter { owner: at.2, class: id }, made);
        self.infos[large(id.0)].calls = Some(calls);
        self.function(calls);
        Ok(own)
    }
}

type Held = (Vec<Field>, Vec<ExprId>, Vec<bool>);

impl<'a> FnCx<'_, 'a> {
    pub(crate) fn as_value(
        &mut self,
        id: ast::ExprId,
        wanted: &Type,
        lends: bool,
    ) -> Checked<Option<ExprId>> {
        let exprs = self.exprs;
        if !matches!(exprs[id].kind, Ast::Lambda(_) | Ast::Name(_) | Ast::Attribute(..)) {
            return Ok(None);
        }
        let Some((of, func)) =
            wanted.members().iter().find_map(|one| self.world.func_type(one).map(|func| (one.clone(), func)))
        else {
            return Ok(None);
        };
        let Some(aim) = self.aimed_at(id, Some(&func))? else {
            return Ok(None);
        };
        let span = exprs[id].span;
        self.fits_place(&aim, &func, id)?;
        self.gives_nothing(&aim, &func, id)?;
        let lends = lends && (self.scope.unit > 0 || *wanted == of);
        let (fields, parts, pointed) = self.parts_held(&aim, id, lends)?;
        let name = self.world.text(self.scope.unit, id).into();
        let name = if matches!(exprs[id].kind, Ast::Lambda(_)) { LAMBDA.into() } else { name };
        let class =
            self.world.closure(&of, fields, Adapt { target: aim.target, pointed }, (name, span, self.id))?;
        let made = self.add(ExprKind::Make(parts), class, span);
        Ok(Some(self.add(ExprKind::Into(made), of, span)))
    }

    fn gives_nothing(&mut self, aim: &Aim, func: &FuncType, id: ast::ExprId) -> Checked<()> {
        let (Target::Function(of), Ast::Lambda(lambda)) = (&aim.target, &self.exprs[id].kind) else {
            return Ok(());
        };
        let given = self.world.func(*of).result.clone().unwrap_or(Type::None);
        let [ast::Stmt { kind: ast::StmtKind::Return(Some(value)), .. }] = &lambda.body[..] else {
            return Ok(());
        };
        if func.result != Type::None || matches!(given, Type::None | Type::Never | Type::Unknown) {
            return Ok(());
        }
        let text = "this lambda returns None and cannot return a value";
        self.fail(Code::InvalidReturnType, self.exprs[*value].span, text)
    }

    fn parts_held(&mut self, aim: &Aim, id: ast::ExprId, lends: bool) -> Checked<Held> {
        let span = self.exprs[id].span;
        let count = Field { name: "$holders".into(), kind: Type::Int };
        let (mut fields, mut parts, mut pointed) = (vec![count], vec![self.literal_int(0, span)], Vec::new());
        for (at, (value, mode)) in aim.front.iter().enumerate() {
            let kind = self.of(*value);
            let is_shared = self.world.classes.is_shared(&kind);
            let is_held = is_shared && !self.world.classes.is_closure(&kind);
            let points = lends && !(is_held && *mode == Mode::Read);
            if !lends && is_shared {
                self.stays(id, *value, *mode)?;
            }
            let held = if points { Type::Raw(kind.into()) } else { kind };
            parts.push(if points {
                self.add(ExprKind::Refer(*value, *mode), held.clone(), span)
            } else {
                *value
            });
            fields.push(Field { name: format!("c{at}").into(), kind: held });
            pointed.push(points);
        }
        Ok((fields, parts, pointed))
    }

    fn stays(&mut self, id: ast::ExprId, value: ExprId, mode: Mode) -> Checked<()> {
        let ExprKind::Local(local) = self.tree[value].kind else {
            return Ok(());
        };
        let name = self.locals[large(local.0)].name.clone();
        let (span, shown) = (self.exprs[id].span, self.world.text(self.scope.unit, id));
        if mode == Mode::Change && (self.loops > 0 || self.is_named_after(&name, span.end)) {
            let text = format!(
                "`{shown}` changes `{name}`, and CPython's function would share that variable with the code around it, while `{shown}` keeps a value of its own"
            );
            let help = format!(
                "use `{name}` only before `{shown}` is made, and make `{shown}` once outside any loop, or call `{shown}` only where it is written"
            );
            return self.fail_with(Code::SharedReference, span, text, Fix::help(help));
        }
        if mode == Mode::Read && self.is_set_again(&name, span) {
            let text = format!(
                "`{name}` is assigned again, in a loop or by another function, and CPython's function would read its latest value, while `{shown}` keeps the value `{name}` has when it is made"
            );
            let help = Fix::help("make the function in a helper that takes the value as a parameter");
            return self.fail_with(Code::SharedReference, span, text, help);
        }
        Ok(())
    }

    pub(crate) fn is_named_after(&self, name: &Name, end: u32) -> bool {
        let mut found = false;
        let exprs = self.exprs;
        crate::flow::each_expr(exprs, self.body, &mut |id| {
            let expr = &exprs[id];
            found |= expr.span.start >= end && matches!(&expr.kind, Ast::Name(known) if known == name);
        });
        found
    }

    fn is_set_again(&self, name: &Name, at: Span) -> bool {
        let mut found = false;
        crate::flow::each_stmt(self.body, &mut |stmt| {
            let sets = crate::given::stored(self.exprs, std::slice::from_ref(stmt)).contains(name);
            let is_loop = matches!(stmt.kind, ast::StmtKind::For { .. } | ast::StmtKind::While(..));
            let holds = stmt.span.start <= at.start && at.end <= stmt.span.end;
            found |= sets && (stmt.span.start >= at.end || (is_loop && holds));
        });
        found
    }

    pub(crate) fn aimed(&mut self, target: &Target, mut args: Vec<ExprId>, span: Span) -> Checked<ExprId> {
        match target {
            Target::Function(func) => {
                let result = self.result_of(*func, span)?;
                let args = self.completed(*func, args, span)?;
                Ok(self.called((*func, false), args, result, span))
            }
            Target::Class(decl) => self.made_from(*decl, args, span),
            Target::Builtin(Builtin::Print, _) => {
                self.printed(args.into_iter().map(|arg| (arg, false)).collect(), Vec::new(), span)
            }
            Target::Builtin(known, name) => match args.as_slice() {
                [value] => self.of_one(*known, name, *value, span),
                _ => self.miscounted(name, args.len(), span),
            },
            Target::Method(name) => {
                if args.is_empty() {
                    return self.miscounted(name, 0, span);
                }
                let own = args.remove(0);
                let of = self.of(own);
                if let Some(func) = of.class().and_then(|class| self.world.method(class, name)) {
                    args.insert(0, own);
                    let mut args = self.completed(func, args, span)?;
                    let own = args.remove(0);
                    return self.send(func, own, args, span);
                }
                args.insert(0, own);
                let known = [format!("{of}_{name}__{}", args.len() - 1), format!("{of}_{name}")];
                for known in known {
                    if self.world.has_library(&known) {
                        let func = self.world.library(&known)?;
                        let args = self.completed(func, args, span)?;
                        let result = self.result_of(func, span)?;
                        return Ok(self.called((func, false), args, result, span));
                    }
                }
                self.no_method(&of, name, span)
            }
        }
    }

    fn completed(&mut self, func: FuncId, args: Vec<ExprId>, span: Span) -> Checked<Vec<ExprId>> {
        let params = self.world.func(func).params.clone().ok_or(Failed)?;
        let is_method = self.world.func(func).home.is_some();
        let count = args.len();
        let mut given = args.into_iter();
        let mut out = Vec::new();
        for (at, param) in params.iter().enumerate() {
            if param.passing == ast::Passing::Rest {
                let steps = given.by_ref().map(Step::of).collect();
                out.push(self.packed_steps(param, steps, span)?);
                continue;
            }
            let next = if is_by_name(param) { None } else { given.next() };
            let value = match (next, &param.default) {
                (Some(value), _) => value,
                (None, Some(default)) => self.default(default, span)?,
                (None, None) => {
                    let name = self.world.func(func).name.clone();
                    return self.miscounted(&name, count, span);
                }
            };
            if at == 0 && is_method {
                out.push(value);
                continue;
            }
            let got = self.of(value);
            match self.fitted(value, &param.kind) {
                Some(value) => out.push(value),
                None => {
                    let name = self.world.func(func).name.clone();
                    let text = format!("argument {} of `{name}` must be {}, got {got}", at + 1, param.kind);
                    return self.fail(Code::InvalidArgumentType, span, text);
                }
            }
        }
        if given.next().is_some() {
            let name = self.world.func(func).name.clone();
            return self.miscounted(&name, count, span);
        }
        Ok(out)
    }

    fn made_from(&mut self, decl: usize, args: Vec<ExprId>, span: Span) -> Checked<ExprId> {
        if !self.world.class_vars(decl).is_empty() {
            return self.unsupported("a generic class used as a value", span);
        }
        let class = self.world.class(decl, Vec::new());
        if self.takes_anything(class) {
            return self.made_error(class, args, span);
        }
        if let Some(init) = self.world.method(class, "__init__") {
            let own = self.result_of(init, span)?;
            let args = self.completed(init, args, span)?;
            return Ok(self.called((init, false), args, own, span));
        }
        let fields = self.world.classes[class].fields.clone();
        let is_plain = self.world.infos[large(class.0)].rules.iter().all(|rule| rule.factory.is_none());
        if fields.len() != args.len() || !is_plain {
            return self.unsupported("this class used as a value", span);
        }
        let mut parts = Vec::new();
        for (field, value) in fields.iter().zip(args) {
            let Some(value) = self.fitted(value, &field.kind) else {
                let text = format!("`{}` must be {}", field.name, field.kind);
                return self.fail(Code::InvalidArgumentType, span, text);
            };
            parts.push(value);
        }
        let own = self.world.own_type(class);
        let made = self.add(ExprKind::Make(parts), own, span);
        Ok(self.opened(made))
    }

    pub(crate) fn adapted(&mut self, adapt: &Adapt) -> Vec<Stmt> {
        let span = self.world.func(self.id).span;
        self.reached = false;
        let made = self.adapted_body(adapt, span);
        made.unwrap_or_default().into_iter().map(|kind| Stmt { kind, span }).collect()
    }

    fn adapted_body(&mut self, adapt: &Adapt, span: Span) -> Checked<Vec<StmtKind>> {
        let mut args = Vec::new();
        let own = self.local_read(LocalId(0), span);
        for (at, points) in adapt.pointed.iter().enumerate() {
            let class = self.of(own).class().ok_or(Failed)?;
            let kind = self.world.classes[class].fields[at + 1].kind.clone();
            let field = self.add(ExprKind::Field(own, at + 1), kind.clone(), span);
            args.push(match kind {
                Type::Raw(of) if *points => {
                    let of = (*of).clone();
                    let zero = self.literal_int(0, span);
                    let reads = self.world.library_for("raw_at", vec![of.clone()])?;
                    self.called((reads, false), vec![field, zero], of, span)
                }
                _ => field,
            });
        }
        for at in 1..self.locals.len() {
            args.push(self.local_read(LocalId(small(at)), span));
        }
        let made = self.aimed(&adapt.target, args, span)?;
        let wanted = self.world.func(self.id).result.clone().unwrap_or(Type::None);
        if wanted == Type::None {
            return Ok(vec![StmtKind::Expr(made), StmtKind::Return(None)]);
        }
        let got = self.of(made);
        match self.fitted(made, &wanted) {
            Some(made) => Ok(vec![StmtKind::Return(Some(made))]),
            None => {
                let text = format!("this function gives {got}, but its place takes one that gives {wanted}");
                self.fail(Code::InvalidArgumentType, span, text)
            }
        }
    }

    pub(crate) fn local_read(&mut self, LocalId(at): LocalId, span: Span) -> ExprId {
        let kind = self.locals[large(at)].kind.clone();
        self.add(ExprKind::Local(LocalId(at)), kind, span)
    }

    pub(crate) fn no_value<T>(&mut self, name: &str, span: Span) -> Checked<T> {
        let text = format!("`{name}` is kept as a value only where its type is written");
        let fix = Fix::help("write `Callable[[...], ...]` as the type of the place that takes it");
        self.fail_with(Code::LentFunction, span, text, fix)
    }

    pub(crate) fn name_read(&mut self, id: ast::ExprId, name: &Name, span: Span) -> Checked<ExprId> {
        match self.function_alone(id, name, span)? {
            Some(made) => Ok(made),
            None => self.name(name, span),
        }
    }

    fn function_alone(&mut self, id: ast::ExprId, name: &Name, span: Span) -> Checked<Option<ExprId>> {
        let is_written = matches!(self.world.bound(self.scope.unit, name), Some((_, Bound::Function(_))));
        if self.nested_named(name).is_none() && (self.is_variable(name) || !is_written) {
            return Ok(None);
        }
        let Some(aim) = self.aimed_at(id, None)? else {
            return Ok(None);
        };
        let Some(shown) = self.shown_type(&aim, span)? else {
            return Ok(None);
        };
        let of = self.world.callable(shown)?;
        self.expected(id, Some(&of)).map(Some)
    }

    pub(crate) fn lambda_alone(
        &mut self,
        id: ast::ExprId,
        wanted: Option<&Type>,
        span: Span,
    ) -> Checked<ExprId> {
        if wanted.is_some_and(Type::is_unknown) && !self.world.errors.is_empty() {
            return Err(Failed);
        }
        if let Ast::Lambda(func) = &self.exprs[id].kind
            && func.params.is_empty()
        {
            let given = FuncType { params: Vec::new(), result: Type::Unknown };
            let aim = self.aimed_at(id, Some(&given))?.ok_or(Failed)?;
            let shown = self.shown_type(&aim, span)?.ok_or(Failed)?;
            let of = self.world.callable(shown)?;
            return self.expected(id, Some(&of));
        }
        self.untyped_lambda(span)
    }

    pub(crate) fn untyped_lambda<T>(&mut self, span: Span) -> Checked<T> {
        let text = "a lambda takes its parameter types from the `Callable[...]` it is assigned to or passed to, or from the `key` of sorted, list.sort, min and max";
        let help = "annotate the variable or field `Callable[...]`, or define the function with `def`";
        self.fail_with(Code::LentFunction, span, text, Fix::help(help))
    }

    pub(crate) fn called_value(
        &mut self,
        own: ExprId,
        call: &ast::Call,
        span: Span,
    ) -> Checked<Option<ExprId>> {
        let of = self.of(own);
        let Some(class) = of.class() else { return Ok(None) };
        let is_kept = self.world.func_type(&of).is_some();
        let Some(func) = self.world.method(class, CALLS) else {
            return Ok(None);
        };
        if is_kept && !call.keywords.is_empty() {
            let text = "a function value takes its arguments by position";
            return self.fail(Code::InvalidArguments, span, text);
        }
        self.invoke(func, crate::args::Sent { own: Some(own), call, made: Vec::new() }, span).map(Some)
    }

    pub(crate) fn never_body(&mut self, span: Span) -> Checked<Vec<StmtKind>> {
        let never = self.library("never_called", Vec::new(), span)?;
        Ok(vec![StmtKind::Expr(never)])
    }
}
