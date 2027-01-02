use types::syntax::Literal;
use types::syntax::diagnostics::{Code, Fix, Span, large};
use types::{ExprId, ExprKind, Handler, Hold, LocalId, Stmt, StmtKind, Type};

use crate::context::FnCx;
use crate::{Checked, Failed};
use declare::name::names::{classes, functions};
use declare::world::in_program;

const TOLD: usize = 2;

impl FnCx<'_, '_> {
    pub(super) fn untold(&mut self, span: Span) -> Checked<Vec<ExprId>> {
        let base = self.error_class()?;
        let fields = self.world.classes[base].fields.clone();
        let mut out = Vec::new();
        for field in fields.iter().skip(TOLD) {
            let made = match &field.kind {
                Type::Bool => self.literal(&Literal::Bool(false), span)?,
                Type::Int => self.literal(&Literal::Int(0), span)?,
                Type::Union(_) => self.literal(&Literal::None, span)?,
                Type::Str => self.text_literal("", span),
                many if self.world.args_as(many, classes::LIST).is_none() => {
                    self.library(functions::NO_ORIGIN, Vec::new(), span)?
                }
                many => self.listed(types::syntax::Many::List, &[], Some(many), span)?,
            };
            out.push(self.fitted(made, &field.kind).ok_or(Failed)?);
        }
        Ok(out)
    }

    pub(crate) fn told_nothing(&mut self, own: ExprId, span: Span) -> Checked<Vec<StmtKind>> {
        let mut out = Vec::new();
        for (at, value) in self.untold(span)?.into_iter().enumerate() {
            let into = self.add(ExprKind::Field(own, at + TOLD), self.of(value), span);
            out.push(StmtKind::Store(into, value));
        }
        Ok(out)
    }

    fn joined_to(&mut self, error: LocalId, before: LocalId, span: Span) -> Checked<StmtKind> {
        let base = self.world.error_type()?;
        let mut both = Vec::new();
        for local in [error, before] {
            let read = self.local_read(local, span);
            both.push(self.fitted(read, &base).ok_or(Failed)?);
        }
        Ok(StmtKind::Expr(self.library(functions::JOIN_ERRORS, both, span)?))
    }

    pub(super) fn caused(
        &mut self,
        made: ExprId,
        cause: Option<ExprId>,
        span: Span,
    ) -> Checked<(Vec<StmtKind>, ExprId)> {
        if !self.scope.in_program() || !self.world.reads_chains() {
            return Ok((cause.map(StmtKind::Expr).into_iter().collect(), made));
        }
        let (local, read) = self.kept(made);
        let mut out = vec![StmtKind::Set(local, made)];
        if let Some(cause) = cause {
            let base = self.world.error_type()?;
            let error = self.local_read(local, span);
            let error = self.fitted(error, &base).ok_or(Failed)?;
            let cause = self.fitted(cause, &Type::union([base, Type::None])).ok_or(Failed)?;
            out.push(StmtKind::Expr(self.library(functions::CAUSE_ERROR, vec![error, cause], span)?));
        }
        if let Some(caught) = self.caught.last().copied() {
            out.push(self.joined_to(local, caught, span)?);
        }
        Ok((out, read))
    }

    pub(crate) fn chained(
        &mut self,
        (caught, body): (LocalId, Vec<Stmt>),
        written: &[types::syntax::Stmt],
        span: Span,
    ) -> Checked<Vec<Stmt>> {
        let (exprs, mut works) = (self.exprs, false);
        declare::read::flow::each_expr(exprs, written, &mut |id| {
            works |= !matches!(
                exprs[id].kind,
                types::syntax::ExprKind::Literal(_) | types::syntax::ExprKind::Name(_)
            );
        });
        if works { self.linked(caught, body, span) } else { Ok(body) }
    }

    pub(super) fn linked(&mut self, caught: LocalId, body: Vec<Stmt>, span: Span) -> Checked<Vec<Stmt>> {
        if !self.scope.in_program() || !self.world.reads_chains() {
            return Ok(body);
        }
        let base = self.world.error_type()?;
        let mut out = Vec::new();
        if let Some(outer) = self.caught.last().copied() {
            out.push(self.joined_to(caught, outer, span)?);
        }
        let error = self.local_read(caught, span);
        let (kept, _) = self.kept(error);
        out.push(StmtKind::Set(kept, error));
        let raised = self.held(&"".into(), base, span, Hold::Own);
        let joins = self.joined_to(raised, kept, span)?;
        let again = [joins, StmtKind::Delete(kept), StmtKind::Delete(caught), StmtKind::RaiseAgain(raised)]
            .map(|kind| Stmt { kind, span });
        let classes = vec![self.error_class()?];
        let handler = Handler { classes, caught: raised, body: again.into() };
        out.push(StmtKind::Try(body, vec![handler], Vec::new()));
        out.push(StmtKind::Delete(kept));
        Ok(out.into_iter().map(|kind| Stmt { kind, span }).collect())
    }

    fn shares_parts(&mut self, func: &types::syntax::Function, args: &[Type], span: Span) -> Checked<()> {
        let [of] = args else { return Ok(()) };
        let holds = |one: &Type| !self.world.classes.is_shared(one) && one.lent().is_none();
        let is_deep = match of {
            Type::Tuple(all) => all.iter().any(holds),
            _ => of.class().is_some_and(|class| {
                let info = &self.world.infos[large(class.0)];
                let is_own = self.world.class_decls[info.decl].in_program();
                let fields = self.world.classes[class].fields.iter().filter(|_| is_own);
                info.args.iter().any(holds) || fields.map(|field| &field.kind).any(holds)
            }),
        };
        if !is_deep {
            return Ok(());
        }
        let runner = self.world.input.sources.text(span).split('(').next().unwrap_or_default().to_owned();
        let whole = self.world.input.sources.text(span).to_owned();
        let given = whole.strip_prefix(&runner).unwrap_or_default().to_owned();
        let text = format!("`{runner}` copies only the outer {of} in CPython");
        let deep = format!("{}deep{}", runner.strip_suffix(&*func.name).unwrap_or_default(), func.name);
        let help =
            format!("use `{deep}{given}`, only where no later change of it has to show in both places");
        self.fail_with(Code::SharedReference, span, text, Fix::help(help))
    }

    fn copies_no_file(
        &mut self,
        (unit, func): (usize, &types::syntax::Function),
        args: &[Type],
        span: Span,
    ) -> Checked<()> {
        let copies =
            |name| declare::func::funcs::has(&self.world.units[unit].module.exprs, &func.decorators, name);
        if !in_program(unit) && (copies("shares") || copies("separates")) && self.world.holds_open(args) {
            let text = format!("`{}` cannot copy an open file", func.name);
            let fix = Fix::help("hand on the file itself, or open it again");
            return self.fail_with(Code::InvalidArgumentType, span, text, fix);
        }
        Ok(())
    }

    pub(crate) fn separated(
        &mut self,
        (unit, func): (usize, &types::syntax::Function),
        args: &[Type],
        span: Span,
    ) -> Checked<()> {
        self.copies_no_file((unit, func), args, span)?;
        let is_shared = args.iter().any(|of| {
            let is_one = of.class().is_some_and(|class| self.world.classes[class].counts.is_some());
            let holds = |one: &Type| {
                let class = one.class().map(|class| &self.world.classes[class]);
                class.is_some_and(|class| class.counts.is_some() && !class.is_function)
            };
            !is_one && self.world.classes.reaches(vec![of.clone()], holds)
        });
        let exprs = &self.world.units[unit].module.exprs;
        if !in_program(unit)
            && self.scope.in_program()
            && declare::func::funcs::has(exprs, &func.decorators, "shares")
        {
            return self.shares_parts(func, args, span);
        }
        if in_program(unit) || !is_shared || !declare::func::funcs::has(exprs, &func.decorators, "separates")
        {
            return Ok(());
        }
        let text = format!("`{}` copies one exception at a time, and this value holds some", func.name);
        let fix = Fix::help("copy each exception by itself, or hand on the value".to_owned());
        self.fail_with(Code::UnsupportedSyntax, span, text, fix)
    }

    pub(crate) fn args_shown(&mut self, value: ExprId, span: Span) -> Checked<Option<ExprId>> {
        let (ExprKind::Call(func, args) | ExprKind::Virtual(func, args)) = &self.tree[value].kind else {
            return Ok(None);
        };
        let (func, args) = (*func, args.clone());
        let home = self.world.func(func).decl.map(|decl| decl.name.clone());
        let own = args.first().copied().filter(|_| home.is_some_and(|name| &*name == "args"));
        let Some(own) = own else {
            return Ok(None);
        };
        let of = self.of(own);
        if !self.is_error(&of)? || self.world.func(func).scope.in_program() {
            return Ok(None);
        }
        let class = of.class().ok_or(Failed)?;
        let shown = self.world.method(class, "_BaseException__shown_args").ok_or(Failed)?;
        Ok(Some(self.send(shown, own, Vec::new(), span)?))
    }
}
