use types::syntax::diagnostics::{Code, Fix, Span};
use types::syntax::{self as ast, ExprKind as AstKind, Literal, Name, StmtKind as Ast, Unary};
use types::{ExprId, ExprKind, LocalId, Stmt, StmtKind, Type};

use crate::context::FnCx;
use crate::flow::{each_expr, leaves_loop};
use crate::given::{given_by, names_in, stored};
use crate::narrow::{Known, Narrowed};
use crate::sources::Source;
use crate::{Checked, Failed};

impl<'a> FnCx<'_, 'a> {
    pub(crate) fn block(&mut self, body: &'a [ast::Stmt]) -> Vec<Stmt> {
        let mut out = Vec::new();
        for stmt in body {
            let made = self.stmt(stmt);
            let leaves = matches!(stmt.kind, Ast::Return(_) | Ast::Raise(..) | Ast::Break | Ast::Continue);
            self.reached &= !leaves;
            match made {
                Ok(made) => out.extend(made.into_iter().map(|kind| Stmt { kind, span: stmt.span })),
                Err(Failed) => self.lose(stmt),
            }
        }
        out
    }

    pub(crate) fn lose(&mut self, stmt: &'a ast::Stmt) {
        let is_open = self.scope.vars.iter().any(|(_, kind)| kind.is_unknown());
        if !self.learned && !is_open {
            self.world.lost.get_or_insert(stmt.span);
        }
        for name in stored(self.exprs, std::slice::from_ref(stmt)) {
            if !self.globals.contains(&name) && !self.names.contains_key(&name) {
                let local = self.local(&name, Type::Unknown, stmt.span);
                self.names.insert(name, local);
            }
        }
    }

    fn stmt(&mut self, stmt: &'a ast::Stmt) -> Checked<Vec<StmtKind>> {
        match &stmt.kind {
            Ast::Assign(..) | Ast::Annotated { .. } | Ast::Augmented(..) => self.store(stmt),
            Ast::If { .. } | Ast::While(..) | Ast::For { .. } => self.branch(stmt),
            Ast::Expr(id) => self.expr_stmt(*id, stmt.span),
            Ast::Return(_) if self.clause.is_some() => self.leaves_clause("return", stmt.span),
            Ast::Return(Some(value)) if self.yields.as_ref().is_some_and(|yields| yields.delegates) => {
                Ok(vec![StmtKind::Expr(self.yielded_from(*value, stmt.span)?)])
            }
            Ast::Return(_) if self.world.gives_itself(self.id) => Ok(vec![StmtKind::Return(None)]),
            Ast::Return(value) => self.returned(*value, stmt.span).map(|kind| vec![kind]),
            Ast::Raise(what, cause) => self.raised(*what, *cause, stmt.span),
            Ast::Try(tried) => self.tried(tried, stmt.span),
            Ast::Assert(test, message) => self.asserted(*test, *message),
            Ast::Match(subject, cases) => self.matched(*subject, cases, stmt.span),
            Ast::With { items, body, is_async } => Ok(self
                .within((items, body, *is_async), stmt.span)?
                .into_iter()
                .map(|stmt| stmt.kind)
                .collect()),
            _ => self.other(stmt),
        }
    }

    fn expr_stmt(&mut self, id: ast::ExprId, span: Span) -> Checked<Vec<StmtKind>> {
        if matches!(self.exprs[id].kind, AstKind::Literal(Literal::Str(_))) {
            return Ok(Vec::new());
        }
        if let AstKind::Yield(value) = self.exprs[id].kind {
            return self.yielded(value, span);
        }
        if let AstKind::Await(of) = self.exprs[id].kind {
            let made = self.awaited_only(of, span)?;
            self.reached &= self.of(made) != Type::Never;
            return Ok(vec![StmtKind::Expr(made)]);
        }
        if let Some(stored) = self.set_by_name(id, span)? {
            return Ok(stored);
        }
        if let Some(made) = self.super_init(id, span)? {
            return Ok(made);
        }
        self.alone = Some(id);
        let made = self.iterating(id)?;
        self.unawaited(made)?;
        self.reached &= self.of(made) != Type::Never;
        Ok(vec![StmtKind::Expr(made)])
    }

    fn other(&mut self, stmt: &'a ast::Stmt) -> Checked<Vec<StmtKind>> {
        match &stmt.kind {
            Ast::Break if self.loops > 0 => Ok(self.left_loops()),
            Ast::Continue if self.loops > 0 => Ok(vec![StmtKind::Continue]),
            Ast::Break if self.clause.is_some() => self.leaves_clause("break", stmt.span),
            Ast::Continue if self.clause.is_some() => self.leaves_clause("continue", stmt.span),
            Ast::Break => self.fail(Code::InvalidSyntax, stmt.span, "'break' outside loop"),
            Ast::Continue => self.fail(Code::InvalidSyntax, stmt.span, "'continue' not properly in loop"),
            Ast::Pass | Ast::Global(_) | Ast::Function(_) => Ok(Vec::new()),
            Ast::Nonlocal(names) => self.declared_first(names, stmt.span),
            Ast::Other(what) => self.unsupported(what, stmt.span),
            Ast::Delete(targets) => self.deleted(targets, stmt.span),
            _ => self.unsupported("this statement here", stmt.span),
        }
    }

    fn declared_first(&mut self, names: &[Name], span: Span) -> Checked<Vec<StmtKind>> {
        let mut early = None;
        each_expr(self.exprs, self.body, &mut |id| {
            let expr = &self.exprs[id];
            if let ast::ExprKind::Name(name) = &expr.kind
                && expr.span.start < span.start
                && names.contains(name)
            {
                early.get_or_insert(name.clone());
            }
        });
        let Some(name) = early else {
            return Ok(Vec::new());
        };
        let text = format!("name '{name}' is used prior to nonlocal declaration");
        self.fail_with(Code::InvalidSyntax, span, text, Fix::help("move it to the top of its function"))
    }

    pub(crate) fn declare_globals(&mut self, body: &'a [ast::Stmt]) {
        for stmt in body {
            match &stmt.kind {
                Ast::Global(names) => names.iter().for_each(|name| self.global(name, stmt.span)),
                Ast::If { then, other, .. } => {
                    [then, other].map(|b| self.declare_globals(b)).into_iter().collect()
                }
                Ast::While(_, inside) | Ast::For { inside, .. } => {
                    self.declare_globals(&inside.body);
                    self.declare_globals(&inside.other);
                }
                _ => {}
            }
        }
    }

    fn global(&mut self, name: &Name, span: Span) {
        if self.world.units[self.scope.unit].found.value(name).is_none() {
            let text =
                format!("`{name}` is not a module value: assign it at the top level, as `{name} = ...`");
            self.world.error(Code::UnsupportedSyntax, span, text);
            let local = self.local(name, Type::Unknown, span);
            self.names.insert(name.clone(), local);
            return;
        }
        self.globals.insert(name.clone());
        let exprs = self.exprs;
        let mut before = false;
        each_expr(exprs, self.body, &mut |id| {
            let expr = &exprs[id];
            before |= expr.span.start < span.start && matches!(&expr.kind, AstKind::Name(n) if n == name);
        });
        if before {
            let text = format!("`{name}` is used before its `global` statement");
            self.world.error_with(Code::UnsupportedSyntax, span, text, Fix::help("move it to the top"));
        }
    }

    fn answer(&self, test: ExprId) -> Option<bool> {
        match &self.tree[test].kind {
            ExprKind::Literal(Literal::Bool(answer)) => Some(*answer),
            ExprKind::Unary(Unary::Not, of) => self.answer(*of).map(|answer| !answer),
            _ => None,
        }
    }

    fn if_else(
        &mut self,
        stmt: &'a ast::Stmt,
        test: ast::ExprId,
        (then, other): (&'a [ast::Stmt], &'a [ast::Stmt]),
    ) -> Checked<Vec<StmtKind>> {
        let is_written = matches!(self.exprs[test].kind, AstKind::Literal(_));
        let test = self.tested(test);
        let answer = test.as_ref().ok().and_then(|(test, _)| self.answer(*test));
        if let Some(answer) = answer.filter(|_| !is_written) {
            let body = self.block(if answer { then } else { other });
            return Ok(body.into_iter().map(|stmt| stmt.kind).collect());
        }
        let outer = self.narrowed.clone();
        let (yes, no) = test.as_ref().map(|(_, known)| known.clone()).unwrap_or_default();
        let reached = self.reached;
        self.narrow(&yes);
        let then = self.apart_in(stmt, 0, |cx| cx.block(then));
        let first = (self.reached, std::mem::replace(&mut self.narrowed, outer));
        self.reached = reached;
        self.narrow(&no);
        let other = self.apart_in(stmt, 1, |cx| cx.block(other));
        let second = (self.reached, std::mem::take(&mut self.narrowed));
        if let Some(answer) = answer {
            self.meet(vec![if answer { first } else { second }]);
            return Ok((if answer { then } else { other }).into_iter().map(|stmt| stmt.kind).collect());
        }
        self.meet(vec![first, second]);
        Ok(vec![StmtKind::If(test?.0, then, other)])
    }

    fn branch(&mut self, stmt: &'a ast::Stmt) -> Checked<Vec<StmtKind>> {
        if let Ast::For { .. } = &stmt.kind {
            return self.apart_in(stmt, 0, |cx| cx.branched(stmt));
        }
        self.branched(stmt)
    }

    fn branched(&mut self, stmt: &'a ast::Stmt) -> Checked<Vec<StmtKind>> {
        match &stmt.kind {
            Ast::If { test, then, other } => self.if_else(stmt, *test, (then, other)),
            Ast::While(test, inside) => self.while_loop(*test, inside),
            Ast::For { target, items, inside, is_async: false } if self.is_deep(*items) => {
                self.for_deep(stmt, (*target, *items), inside)
            }
            Ast::For { target, items, inside, is_async }
                if *is_async || !self.is_counted(*target, *items) =>
            {
                let source = self.looped_source(*items, *is_async, &inside.body);
                self.for_each(stmt, (*target, *items, source), inside)
            }
            Ast::For { target, items, inside, .. } => self.counted_loop(stmt, (*target, *items), inside),
            _ => Err(Failed),
        }
    }

    fn looped_source(
        &mut self,
        items: ast::ExprId,
        is_async: bool,
        body: &'a [ast::Stmt],
    ) -> Checked<Source> {
        if !is_async {
            return self.source(items);
        }
        let kept = self.keeps_source(items, body);
        let source = self.waited_source(items);
        kept.and(source)
    }

    fn counted_loop(
        &mut self,
        stmt: &'a ast::Stmt,
        (target, items): (ast::ExprId, ast::ExprId),
        inside: &'a ast::Loop,
    ) -> Checked<Vec<StmtKind>> {
        let range = self.range(target, items);
        if range.is_err() {
            self.lose(stmt);
        }
        self.forget_changed(items, inside);
        let outer = self.narrowed.clone();
        let (mut body, other) = self.looped(inside, outer);
        let (mut out, range) = range?;
        if let Some(kind) = self.counts_in_module(target, range.target) {
            body.insert(0, Stmt { kind, span: stmt.span });
        }
        out.push(StmtKind::For(range, body, other));
        Ok(out)
    }

    fn for_each(
        &mut self,
        stmt: &'a ast::Stmt,
        (target, items, source): (ast::ExprId, ast::ExprId, Checked<Source>),
        inside: &'a ast::Loop,
    ) -> Checked<Vec<StmtKind>> {
        let taken = source.and_then(|source| {
            let binds = self.take(target, source.gives, items)?;
            Ok((source.before, source.test, binds, (source.keeps, source.after)))
        });
        if taken.is_err() {
            self.lose(stmt);
        }
        self.forget_changed(items, inside);
        let outer = self.without_target(target);
        let (body, other) = self.looped(inside, outer);
        let (mut out, test, binds, (keeps, after)) = taken?;
        let all = |kinds: Vec<StmtKind>| kinds.into_iter().map(|kind| Stmt { kind, span: stmt.span });
        let mut inner: Vec<Stmt> = all(binds).chain(body).collect();
        if let Some((first, test)) = keeps {
            inner = all(first).chain(all(vec![StmtKind::If(test, inner, Vec::new())])).collect();
        }
        let first = if other.is_empty() { Vec::new() } else { all(after.clone()).collect::<Vec<_>>() };
        let other = first.into_iter().chain(other).collect();
        out.push(StmtKind::While(test, inner, other));
        out.extend(after);
        Ok(out)
    }

    pub(crate) fn without_target(&self, target: ast::ExprId) -> Narrowed {
        let mut names = std::collections::BTreeSet::new();
        names_in(self.exprs, target, &mut names);
        let locals: Vec<LocalId> = names.iter().filter_map(|name| self.names.get(name)).copied().collect();
        let mut outer = self.narrowed.clone();
        outer.retain(|spot, _| !spot.is_of(&locals));
        outer
    }

    fn while_loop(&mut self, id: ast::ExprId, inside: &'a ast::Loop) -> Checked<Vec<StmtKind>> {
        self.forget_changed(id, inside);
        let test = self.tested(id);
        let (yes, no) = test.as_ref().map(|(_, known)| known.clone()).unwrap_or_default();
        let outer = self.narrowed.clone();
        self.narrow(&yes);
        let forever = matches!(self.exprs[id].kind, AstKind::Literal(Literal::Bool(true)));
        self.narrow_after = if leaves_loop(&inside.body) { Known::new() } else { no };
        let (body, other) = self.looped(inside, outer);
        self.reached &= !forever || leaves_loop(&inside.body);
        Ok(vec![StmtKind::While(test?.0, body, other)])
    }

    pub(crate) fn forget_changed(&mut self, test: ast::ExprId, inside: &'a ast::Loop) {
        let mut names = given_by(self.exprs, &[test]);
        names.extend(stored(self.exprs, &inside.body));
        let mut fields = Vec::new();
        let exprs = self.exprs;
        let mut keep = |id: ast::ExprId| {
            if let AstKind::Attribute(_, name) = &exprs[id].kind {
                fields.push(name.clone());
            } else if let AstKind::Subscript(_, key) = &exprs[id].kind
                && let AstKind::Literal(Literal::Str(name)) = &exprs[*key].kind
            {
                fields.push(name.clone());
            }
        };
        crate::flow::each_stmt(&inside.body, &mut |stmt| {
            if let Ast::Assign(targets, _) = &stmt.kind {
                targets.iter().for_each(|target| keep(*target));
            } else if let Ast::Annotated { target, .. } | Ast::Augmented(target, ..) = &stmt.kind {
                keep(*target);
            }
        });
        let mut calls = false;
        let mut find = |id: ast::ExprId| calls |= matches!(exprs[id].kind, AstKind::Call(_));
        each_expr(exprs, &inside.body, &mut find);
        crate::flow::walk(exprs, test, &mut find);
        self.enter_loop(&names, &fields, calls);
    }

    pub(crate) fn looped(&mut self, inside: &'a ast::Loop, outer: Narrowed) -> (Vec<Stmt>, Vec<Stmt>) {
        self.looped_until(inside, outer, None)
    }

    pub(crate) fn looped_until(
        &mut self,
        inside: &'a ast::Loop,
        outer: Narrowed,
        leaves: Option<(LocalId, ExprId)>,
    ) -> (Vec<Stmt>, Vec<Stmt>) {
        let leaves = std::mem::replace(&mut self.leaves, leaves);
        let after = std::mem::take(&mut self.narrow_after);
        self.loops += 1;
        let body = self.block(&inside.body);
        self.loops -= 1;
        self.leaves = leaves;
        self.reached = true;
        self.narrowed = outer;
        self.narrow(&after);
        let other = self.block(&inside.other);
        self.reached |= leaves_loop(&inside.body);
        (body, other)
    }

    fn returned(&mut self, value: Option<ast::ExprId>, span: Span) -> Checked<StmtKind> {
        if value.is_none_or(|id| self.is_none(id))
            && let Some(made) = self.own_made(span)
        {
            return Ok(StmtKind::Return(Some(made)));
        }
        let answers = self.yields.as_ref().map(|yields| yields.result.clone());
        let wanted = answers.clone().or_else(|| self.world.func(self.id).result.clone());
        let made = value.map(|id| self.expected(id, wanted.as_ref())).transpose()?;
        let got = made.map_or(Type::None, |id| self.of(id));
        let func = self.world.func_mut(self.id);
        let wanted =
            answers.clone().unwrap_or_else(|| func.result.get_or_insert_with(|| got.clone()).clone());
        if wanted == got || wanted.is_unknown() {
            return Ok(StmtKind::Return(made));
        }
        let name = func.name.clone();
        self.returning = true;
        let fitted = self.returns(made, &wanted, span);
        self.returning = false;
        if let Some(fitted) = fitted {
            return Ok(StmtKind::Return(Some(fitted)));
        }
        if let (Some(id), Some(made)) = (value, made)
            && let Some(failed) = self.not_a_part(&self.told_of(made), &wanted, self.exprs[id].span)
        {
            return Err(failed);
        }
        if let (Some(_), Some(Type::None)) = (value, &answers) {
            let text = format!(
                "generator `{name}` returns a value, and its annotation names none, as `Generator[T, None, R]` does"
            );
            let fix =
                Fix::help("annotate the generator `Generator[T, None, R]` and end it with `return value`");
            let span = value.map_or(span, |id| self.exprs[id].span);
            return self.fail_with(Code::InvalidGenerator, span, text, fix);
        }
        let text = match (value, &wanted) {
            (None, _) => format!("`{name}` must return {wanted}"),
            (_, Type::None) => format!("`{name}` returns None and cannot return a value"),
            _ => format!("`{name}` must return {wanted}, got {got}"),
        };
        self.fail(Code::InvalidReturnType, span, text)
    }

    fn returns(&mut self, made: Option<ExprId>, wanted: &Type, span: Span) -> Option<ExprId> {
        let made = match made {
            Some(made) => made,
            None => self.literal(&Literal::None, span).ok()?,
        };
        self.fitted(made, wanted)
    }
}
