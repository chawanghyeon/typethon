use resolve::Bound;
use types::syntax::diagnostics::{Code, Fix, Span, large};
use types::syntax::{self as ast, ExprKind as Ast, Name};
use types::{ClassId, ExprId, ExprKind, Field, FuncId, FuncType, LocalId, Mode, StmtKind, Type};

use crate::call::aims::is_by_name;
use crate::call::nested::LAMBDA;
use crate::context::FnCx;
use crate::expr::displays::Step;
use crate::{Checked, Failed};
use declare::func::functions::{Adapt, CALLS, Target};
use declare::name::builtins::Builtin;
use declare::name::names::functions;

#[derive(Clone)]
pub(crate) struct Aim {
    pub(crate) target: Target,
    pub(crate) front: Vec<(ExprId, Mode)>,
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
        let is_written = matches!(exprs[id].kind, Ast::Lambda(_) | Ast::Name(_) | Ast::Attribute(..));
        if !is_written && self.binder(id).is_none() {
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
        let (fields, parts, pointed) = self.parts_held(&aim, id, lends)?;
        self.keeps_unchanged(&aim, &func, (id, lends))?;
        let name = match &exprs[id].kind {
            Ast::Lambda(_) => LAMBDA.into(),
            Ast::Call(call) => self.world.text(self.scope.unit, call.callee).into(),
            _ => self.world.text(self.scope.unit, id).into(),
        };
        let class = self.world.closure(
            &of,
            fields,
            Adapt { target: aim.target, pointed, is_outside: false },
            (name, span, self.id),
        )?;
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

    pub(super) fn parts_held(&mut self, aim: &Aim, id: ast::ExprId, lends: bool) -> Checked<Held> {
        let span = self.exprs[id].span;
        let count = Field { name: "$holders".into(), kind: Type::Int };
        let (mut fields, mut parts, mut pointed) = (vec![count], vec![self.literal_int(0, span)], Vec::new());
        for (at, (value, mode)) in aim.front.iter().enumerate() {
            let (part, points) = self.front_part(id, (*value, *mode), lends)?;
            fields.push(Field { name: format!("c{at}").into(), kind: self.of(part) });
            parts.push(part);
            pointed.push(points);
        }
        Ok((fields, parts, pointed))
    }

    fn front_part(
        &mut self,
        id: ast::ExprId,
        (value, mode): (ExprId, Mode),
        lends: bool,
    ) -> Checked<(ExprId, bool)> {
        let span = self.exprs[id].span;
        let kind = self.of(value);
        let is_shared = self.world.classes.is_shared(&kind);
        let is_held = is_shared && !self.world.classes.is_closure(&kind);
        if lends && !(is_held && mode == Mode::Read) {
            return Ok((self.add(ExprKind::Refer(value, mode), Type::Raw(kind.into()), span), true));
        }
        if !lends && is_shared {
            self.stays(id, value, mode)?;
        }
        let is_copied = is_shared && mode == Mode::Read && !self.reads_later(id);
        Ok((if is_copied { self.add(ExprKind::Copy(value), kind, span) } else { value }, false))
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
        if mode == Mode::Read && self.reads_later(id) && self.is_set_again(&name, span) {
            let text = format!(
                "`{name}` is assigned again, in a loop or by another function, and CPython's function would read its latest value, while `{shown}` keeps the value `{name}` has when it is made"
            );
            let help = Fix::help("make the function in a helper that takes the value as a parameter");
            return self.fail_with(Code::SharedReference, span, text, help);
        }
        Ok(())
    }

    fn reads_later(&self, id: ast::ExprId) -> bool {
        match &self.exprs[id].kind {
            Ast::Lambda(_) => true,
            Ast::Name(name) => self.nested_named(name).is_some(),
            Ast::Call(call) => call.args.first().is_some_and(|of| self.reads_later(*of)),
            _ => false,
        }
    }

    pub(crate) fn is_named_after(&self, name: &Name, end: u32) -> bool {
        let mut found = false;
        let exprs = self.exprs;
        declare::read::flow::each_expr(exprs, self.body, &mut |id| {
            let expr = &exprs[id];
            found |= expr.span.start >= end && matches!(&expr.kind, Ast::Name(known) if known == name);
        });
        found
    }

    fn is_set_again(&self, name: &Name, at: Span) -> bool {
        let mut found = false;
        declare::read::flow::each_stmt(self.body, &mut |stmt| {
            let sets = declare::read::given::stored(self.exprs, std::slice::from_ref(stmt)).contains(name);
            let is_loop = matches!(stmt.kind, ast::StmtKind::For { .. } | ast::StmtKind::While(..));
            let holds = stmt.span.start <= at.start && at.end <= stmt.span.end;
            found |= sets && (stmt.span.start >= at.end || (is_loop && holds));
        });
        found
    }

    pub(crate) fn aimed(&mut self, target: &Target, args: Vec<ExprId>, span: Span) -> Checked<ExprId> {
        match target {
            Target::Function(func) => {
                let result = self.result_of(*func, span)?;
                let args = self.completed(*func, args, span)?;
                Ok(self.called((*func, false), args, result, span))
            }
            Target::Bound(func, count, places) => self.called_bound((*func, *count, places), args, span),
            Target::Class(decl) => self.made_from(*decl, args, span),
            Target::Filled(class) => self.made_as(*class, args, span),
            Target::Builtin(known, name) => self.builtin_aimed((*known, name), args, span),
            Target::Method(name) => self.method_aimed(name, args, span),
            Target::Package => self.pythons_called(args, span),
            Target::Start(_) | Target::Field(..) => Err(Failed),
        }
    }

    fn method_aimed(&mut self, name: &Name, mut args: Vec<ExprId>, span: Span) -> Checked<ExprId> {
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
                let func = self.world.library_called(&known, Vec::new())?;
                let args = self.completed(func, args, span)?;
                let result = self.result_of(func, span)?;
                return Ok(self.called((func, false), args, result, span));
            }
        }
        self.no_method(&of, name, span)
    }

    fn builtin_aimed(
        &mut self,
        (known, name): (Builtin, &Name),
        args: Vec<ExprId>,
        span: Span,
    ) -> Checked<ExprId> {
        match args.as_slice() {
            [_, _, ..] if known == Builtin::Best => self.best(name, &args, span),
            [base, power] if known == Builtin::Pow => {
                self.combined(types::syntax::Binary::Pow, *base, *power, span)
            }
            _ if known == Builtin::Print => {
                self.printed(args.into_iter().map(|arg| (arg, false)).collect(), Vec::new(), span)
            }
            [value] => self.of_one(known, name, *value, span),
            [] if matches!(known, Builtin::Int | Builtin::Float | Builtin::Str | Builtin::Bool) => {
                self.emptied(known, span)
            }
            _ => self.miscounted(name, args.len(), span),
        }
    }

    fn completed(&mut self, func: FuncId, args: Vec<ExprId>, span: Span) -> Checked<Vec<ExprId>> {
        let params = self.world.func(func).params.clone().ok_or(Failed)?;
        let count = args.len();
        let mut given = args.into_iter();
        let mut slots = Vec::new();
        for param in &params {
            slots.push(match param.passing {
                ast::Passing::Rest => {
                    let steps = given.by_ref().map(Step::of).collect();
                    Some(self.packed_steps(param, steps, span)?)
                }
                _ if is_by_name(param) => None,
                _ => given.next(),
            });
        }
        if given.next().is_some() {
            let name = self.world.func(func).name.clone();
            return self.miscounted(&name, count, span);
        }
        self.slots_filled(func, slots, span)
    }

    pub(super) fn takes_self(&self, func: FuncId) -> bool {
        let info = self.world.func(func);
        info.home.is_some() && &*info.name != "__init__"
    }

    pub(super) fn slots_filled(
        &mut self,
        func: FuncId,
        slots: Vec<Option<ExprId>>,
        span: Span,
    ) -> Checked<Vec<ExprId>> {
        let params = self.world.func(func).params.clone().ok_or(Failed)?;
        let is_method = self.takes_self(func);
        let count = slots.iter().flatten().count();
        let mut out = Vec::new();
        for (at, (param, slot)) in params.iter().zip(slots).enumerate() {
            let value = match (slot, &param.default) {
                (Some(value), _) => value,
                (None, Some(_)) => self.default_for(param, span)?,
                (None, None) if param.passing == ast::Passing::Rest => {
                    self.packed_steps(param, Vec::new(), span)?
                }
                (None, None) => {
                    let name = self.world.func(func).name.clone();
                    return self.miscounted(&name, count, span);
                }
            };
            if (at == 0 && is_method) || param.passing == ast::Passing::Rest {
                out.push(value);
                continue;
            }
            let got = self.of(value);
            let Some(value) = self.fitted(value, &param.kind) else {
                let name = self.world.func(func).name.clone();
                let text = format!("argument {} of `{name}` must be {}, got {got}", at + 1, param.kind);
                return self.fail(Code::InvalidArgumentType, span, text);
            };
            out.push(value);
        }
        Ok(out)
    }

    fn made_from(&mut self, decl: usize, args: Vec<ExprId>, span: Span) -> Checked<ExprId> {
        let vars = self.world.class_vars(decl).len();
        if vars > 0 && !args.is_empty() {
            return self.unsupported("a generic class used as a value", span);
        }
        let class = self.world.class(decl, vec![Type::Unknown; vars]);
        self.made_as(class, args, span)
    }

    fn made_as(&mut self, class: ClassId, args: Vec<ExprId>, span: Span) -> Checked<ExprId> {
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
        if let Some(value) = self.told_literal(name) {
            return self.literal(&value, span);
        }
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

    fn untyped_lambda<T>(&mut self, span: Span) -> Checked<T> {
        let text = "a lambda takes its parameter types from the `Callable[...]` it is assigned to or passed to, or from the `key` of sorted, list.sort, min and max";
        let help = "annotate the variable or field `Callable[...]`, or define the function with `def`";
        self.fail_with(Code::LentFunction, span, text, Fix::help(help))
    }

    pub(super) fn called_value(
        &mut self,
        own: ExprId,
        call: &ast::Call,
        span: Span,
    ) -> Checked<Option<ExprId>> {
        let of = self.of(own);
        if self.is_package(&of) {
            return self.package_called(own, call, span).map(Some);
        }
        let Some(class) = of.class() else { return Ok(None) };
        let is_kept = self.world.func_type(&of).is_some();
        let Some(func) = self.world.method(class, CALLS) else {
            return Ok(None);
        };
        if is_kept && !call.keywords.is_empty() {
            let text = "a function value takes its arguments by position";
            return self.fail(Code::InvalidArguments, span, text);
        }
        let own = if is_kept && self.is_in_module(own) { self.copied(own, span) } else { own };
        self.invoke(func, crate::call::args::Sent { own: Some(own), call, made: Vec::new() }, span).map(Some)
    }

    pub(crate) fn never_body(&mut self, span: Span) -> Checked<Vec<StmtKind>> {
        let never = self.library(functions::NEVER_CALLED, Vec::new(), span)?;
        Ok(vec![StmtKind::Expr(never)])
    }
}
