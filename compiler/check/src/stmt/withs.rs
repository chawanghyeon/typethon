use std::collections::BTreeSet;
use std::sync::Arc;
use types::syntax::diagnostics::{Code, Fix, Span, large};
use types::syntax::{self as ast, ExprKind as Ast, Literal, Name};
use types::{ExprId, ExprKind, FuncId, Handler, LocalId, Mode, Stmt, StmtKind, Type};

use crate::context::FnCx;
use crate::{Checked, Failed};
use declare::func::withs::{EXIT, EXIT_WAIT, is_exit};
use declare::name::names::{Helper, functions, methods};
use declare::read::given::{names_in, stored};

type Held = (ExprId, FuncId);

type Item = (ast::ExprId, Option<ast::ExprId>);

type Inside<'a> = (&'a [Item], &'a [ast::Stmt], bool);

struct Ends {
    failed: Vec<StmtKind>,
    caught: LocalId,
    passed: Vec<StmtKind>,
    swallows: bool,
    is_outside: bool,
}

fn last_blocks(stmt: &ast::Stmt) -> Vec<&[ast::Stmt]> {
    match &stmt.kind {
        ast::StmtKind::With { body, .. } => vec![body],
        ast::StmtKind::If { then, other, .. } => vec![then, other],
        ast::StmtKind::Match(_, cases) => cases.iter().map(|case| &*case.body).collect(),
        ast::StmtKind::Try(tried) if tried.last.is_empty() => {
            let own = if tried.other.is_empty() { &tried.body } else { &tried.other };
            tried.handlers.iter().map(|one| &*one.body).chain([&**own]).collect()
        }
        _ => Vec::new(),
    }
}

fn ends_with(body: &[ast::Stmt], span: Span) -> bool {
    body.last().is_some_and(|last| {
        last.span == span || last_blocks(last).into_iter().any(|block| ends_with(block, span))
    })
}

fn placed(all: Vec<StmtKind>, span: Span) -> Vec<Stmt> {
    all.into_iter().map(|kind| Stmt { kind, span }).collect()
}

impl<'a> FnCx<'_, 'a> {
    pub(super) fn with(&mut self, inside: Inside<'a>, span: Span) -> Checked<Vec<Stmt>> {
        let outer = std::mem::replace(&mut self.may_hide, false);
        let mut made = self.within(inside, span)?;
        let may_hide = std::mem::replace(&mut self.may_hide, outer);
        let result = self.yields.as_ref().map(|yields| yields.result.clone());
        let result = result.or_else(|| self.world.func(self.id).result.clone());
        let wanted = result.filter(|of| !matches!(of, Type::None | Type::Unknown));
        if let Some(wanted) = wanted.filter(|_| may_hide && self.reached && ends_with(self.body, span)) {
            let wanted = self.text_literal(&wanted.to_string(), span);
            let fails = self.library(functions::NOTHING_GIVEN, vec![wanted], span)?;
            made.push(Stmt { kind: StmtKind::Expr(fails), span });
            self.reached = false;
        }
        Ok(made)
    }

    fn within(&mut self, (items, body, is_async): Inside<'a>, span: Span) -> Checked<Vec<Stmt>> {
        let Some(((of, into), rest)) = items.split_first() else {
            return Ok(self.block(body));
        };
        let at = self.exprs[*of].span;
        let made = self.iterating(*of)?;
        let of_made = self.of(made);
        if let Some(gives) = self.lending(&of_made, is_async) {
            self.holds_iterator(&gives, (*of, is_async))?;
            let swallows = self.world.may_swallow(self.scope.unit, *of);
            return self.lent_by((made, swallows), *into, (rest, body, is_async), at);
        }
        let (enter, exit) = self.managed(made, is_async, at)?;
        let gives_itself = self.world.gives_itself(enter);
        let is_new = self.spot(made).is_none();
        let own = into.filter(|_| is_new && gives_itself).and_then(|into| self.new_name(into));
        if self.loops > 0
            && let Some((name, into)) = &own
            && !stored(self.exprs, body).contains(name)
        {
            self.bind(name, of_made.clone(), *into);
        } else if let Some((name, into)) = own {
            let local = self.bind(&name, of_made.clone(), into);
            let read = self.add(ExprKind::Local(local), of_made, at);
            let entered = self.send_wait(enter, (read, Vec::new()), at, is_async)?;
            let before = vec![StmtKind::Set(local, made), StmtKind::Expr(entered)];
            return self.guarded(before, (read, exit), (rest, body, is_async), span);
        }
        let mut before = Vec::new();
        let read = self.manager(made, (*of, body), &mut before);
        let inside = (rest, body, is_async);
        self.entering(((*of, *into), is_new), (read, enter, exit), (before, span), inside)
    }

    fn lending(&self, of: &Type, is_async: bool) -> Option<Type> {
        let gives = match self.world.iterated(of) {
            Some((gives, _)) => Some(gives),
            None => self.world.waited_items(of).filter(|_| is_async),
        };
        gives.and_then(|gives| if let Type::Raw(of) = gives { Some((*of).clone()) } else { None })
    }

    fn holds_iterator(&mut self, gives: &Type, (of, is_async): (ast::ExprId, bool)) -> Checked<()> {
        if !self.world.classes.is_iterator(gives) && self.world.waited_items(gives).is_none() {
            return Ok(());
        }
        let text = "an iterator stays in the variable its generator call is given to, so no `with` lends it";
        let ends = if is_async { "await items.aclose()" } else { "items.close()" };
        let help =
            format!("give it a name, as `items`, and write `try:` with `finally: {ends}` around its use");
        self.fail_with(Code::PinnedIterator, self.exprs[of].span, text.to_owned(), Fix::help(help))
    }

    fn entering(
        &mut self,
        ((of, into), is_new): (Item, bool),
        (read, enter, exit): (ExprId, FuncId, FuncId),
        (mut before, span): (Vec<StmtKind>, Span),
        inside: Inside<'a>,
    ) -> Checked<Vec<Stmt>> {
        let (at, is_async) = (self.exprs[of].span, inside.2);
        let gives_itself = self.world.gives_itself(enter);
        let made_here = before.first().and_then(|kind| match kind {
            StmtKind::Set(local, _) if is_new => Some(*local),
            _ => None,
        });
        let entered = self.send_wait(enter, (read, Vec::new()), at, is_async)?;
        let ends = made_here.filter(|_| into.is_none() || !gives_itself && !self.lends(entered));
        let mut held = read;
        match into {
            Some(into) if !gives_itself => before.extend(self.set_made(into, entered, of)?),
            Some(into) => {
                before.push(StmtKind::Expr(entered));
                before.extend(self.set_made(into, read, of)?);
                if made_here.is_some() && self.owns_alone(into, read, inside.1) {
                    held = self.expr(into)?;
                }
            }
            None => before.push(StmtKind::Expr(entered)),
        }
        let mut all = self.guarded(before, (held, exit), inside, span)?;
        all.extend(ends.map(|local| Stmt { kind: StmtKind::Delete(local), span }));
        Ok(all)
    }

    fn owns_alone(&self, into: ast::ExprId, read: ExprId, body: &[ast::Stmt]) -> bool {
        let Ast::Name(name) = &self.exprs[into].kind else {
            return false;
        };
        let local = self.names.get(name).map(|local| &self.locals[large(local.0)]);
        local.is_some_and(|local| local.kind == self.of(read) && !self.world.classes.is_shared(&local.kind))
            && !stored(self.exprs, body).contains(name)
    }

    fn managed(&mut self, made: ExprId, is_async: bool, at: Span) -> Checked<(FuncId, FuncId)> {
        let (word, first, last) =
            if is_async { ("async with", "__aenter__", EXIT_WAIT) } else { ("with", "__enter__", EXIT) };
        let missing = match (self.method_of(made, first), self.method_of(made, last)) {
            (Some(enter), Some(exit)) => return Ok((enter, exit)),
            (None, _) => first,
            _ => last,
        };
        let of = self.of(made);
        let text =
            format!("`{word}` takes an object that has `{first}` and `{last}`, and {of} has no `{missing}`");
        self.fail(Code::InvalidCall, at, text)
    }

    fn new_name(&self, into: ast::ExprId) -> Option<(Name, ast::ExprId)> {
        match &self.exprs[into].kind {
            Ast::Name(name) if !self.names.contains_key(name) => Some((name.clone(), into)),
            _ => None,
        }
    }

    pub(crate) fn held_first(&mut self, made: ExprId, before: &mut Vec<StmtKind>) -> ExprId {
        if self.spot(made).is_some() {
            return made;
        }
        let (local, kept) = self.kept(made);
        before.push(StmtKind::Set(local, made));
        kept
    }

    pub(crate) fn caught_error(&mut self, span: Span) -> Checked<(LocalId, ExprId)> {
        let base = self.error_class()?;
        let kind = self.world.type_of(base);
        let caught = self.hidden(kind.clone(), span);
        Ok((caught, self.add(ExprKind::Local(caught), kind, span)))
    }

    fn manager(
        &mut self,
        made: ExprId,
        (of, body): (ast::ExprId, &[ast::Stmt]),
        before: &mut Vec<StmtKind>,
    ) -> ExprId {
        if self.spot(made).is_none() || !self.gives_again(of, body) {
            return self.held_first(made, before);
        }
        let (local, kept) = self.lent(made);
        before.push(self.starts(local, made));
        kept
    }

    fn gives_again(&self, of: ast::ExprId, body: &[ast::Stmt]) -> bool {
        let mut names = BTreeSet::new();
        names_in(self.exprs, of, &mut names);
        let changed = stored(self.exprs, body);
        names.iter().any(|name| changed.contains(name))
    }

    fn exits(
        &mut self,
        (read, exit): Held,
        error: Option<ExprId>,
        is_async: bool,
        span: Span,
    ) -> Checked<ExprId> {
        let count = self.world.func(exit).params.as_ref().ok_or(Failed)?.len();
        let mut made = Vec::new();
        for _ in 1..count {
            made.push(match error {
                Some(error) => error,
                None => self.literal(&Literal::None, span)?,
            });
        }
        self.send_wait(exit, (read, made), span, is_async)
    }

    fn kept_error(
        &mut self,
        caught: LocalId,
        error: ExprId,
        is_async: bool,
        span: Span,
    ) -> Checked<(Vec<StmtKind>, ExprId, Vec<StmtKind>)> {
        if !is_async {
            return Ok((Vec::new(), error, vec![StmtKind::RaiseAgain(caught)]));
        }
        let of = self.of(error);
        let joined = Type::union([of.clone(), Type::None]);
        let made = self.fitted(error, &joined).ok_or(Failed)?;
        let (held, read) = self.kept(made);
        let (again, _) = self.caught_error(span)?;
        let back = self.seen_as(read, of);
        let last = vec![StmtKind::Set(again, back), StmtKind::RaiseAgain(again)];
        Ok((vec![StmtKind::Set(held, made)], read, last))
    }

    fn guarded(
        &mut self,
        before: Vec<StmtKind>,
        held: Held,
        inside: Inside<'a>,
        span: Span,
    ) -> Checked<Vec<Stmt>> {
        let (caught, error) = self.caught_error(span)?;
        let (first, error, again) = self.kept_error(caught, error, inside.2, span)?;
        let answer = self.exits(held, Some(error), inside.2, span)?;
        let swallows = !matches!(self.of(answer), Type::None);
        let is_outside = self.is_package(&self.of(held.0));
        let mut failed = first;
        if swallows {
            let answer = self.truth(answer)?;
            failed.push(StmtKind::If(answer, Vec::new(), placed(again, span)));
        } else {
            failed.push(StmtKind::Expr(answer));
            failed.extend(again);
        }
        let passed = vec![StmtKind::Expr(self.exits(held, None, inside.2, span)?)];
        self.ended(before, Ends { failed, caught, passed, swallows, is_outside }, inside, span)
    }

    fn ended(
        &mut self,
        mut before: Vec<StmtKind>,
        ends: Ends,
        (rest, body, is_async): Inside<'a>,
        span: Span,
    ) -> Checked<Vec<Stmt>> {
        self.may_change();
        let base = self.error_class()?;
        self.guard();
        let left = self.left_ways();
        let body = self.within((rest, body, is_async), span);
        let known = self.unguard();
        let body = body?;
        self.in_ways(left, Self::may_change);
        self.may_hide |= ends.is_outside && !self.reached;
        if ends.swallows {
            self.meet(vec![(self.reached, self.narrowed.clone()), (true, known)]);
        }
        self.may_change();
        let no = self.add(ExprKind::Literal(Literal::Bool(false)), Type::Bool, span);
        let yes = self.add(ExprKind::Literal(Literal::Bool(true)), Type::Bool, span);
        let (is_over, over) = self.kept(no);
        before.push(StmtKind::Set(is_over, no));
        let mut failed = vec![StmtKind::Set(is_over, yes)];
        failed.extend(ends.failed);
        let failed = self.linked(ends.caught, placed(failed, span), span)?;
        let handler = Handler { classes: vec![base], caught: ends.caught, body: failed };
        let tried = StmtKind::Try(body, vec![handler], Vec::new());
        let last = StmtKind::If(over, Vec::new(), placed(ends.passed, span));
        before.push(StmtKind::Finally(placed(vec![tried], span), placed(vec![last], span)));
        Ok(placed(before, span))
    }

    fn lent_by(
        &mut self,
        (made, swallows): (ExprId, bool),
        into: Option<ast::ExprId>,
        inside: Inside<'a>,
        span: Span,
    ) -> Checked<Vec<Stmt>> {
        let (local, read) = self.kept(made);
        let mut before = vec![StmtKind::Set(local, made)];
        if let Some(gives) = self.world.waited_items(&self.of(read)) {
            return self.lent_waiting((read, local, gives), (before, swallows), into, inside);
        }
        let (gives, result) = self.world.iterated(&self.of(read)).ok_or(Failed)?;
        let Type::Raw(gives) = gives else {
            return Err(Failed);
        };
        let of = [(*gives).clone(), result];
        let asked = |cx: &mut Self, name: Helper, args: Vec<ExprId>| {
            let func = cx.world.library_for(name, of.to_vec())?;
            cx.send(func, read, args, span)
        };
        let first = asked(self, functions::ENTERED, Vec::new())?;
        self.given_to(into, first, &mut before)?;
        let (caught, error) = self.caught_error(span)?;
        let failed = vec![StmtKind::Expr(asked(self, functions::LEFT_BY, vec![error])?)];
        let failed = self.never_passed(failed, swallows, span)?;
        let passed = vec![StmtKind::Expr(asked(self, functions::LEFT, Vec::new())?)];
        self.lent_until(local, before, Ends { failed, caught, passed, swallows, is_outside: false }, inside)
    }

    fn never_passed(
        &mut self,
        mut failed: Vec<StmtKind>,
        swallows: bool,
        span: Span,
    ) -> Checked<Vec<StmtKind>> {
        if !swallows {
            let wanted = self.text_literal("an exception that goes on", span);
            failed.push(StmtKind::Expr(self.library(functions::NOTHING_GIVEN, vec![wanted], span)?));
        }
        Ok(failed)
    }

    fn given_to(
        &mut self,
        into: Option<ast::ExprId>,
        first: ExprId,
        before: &mut Vec<StmtKind>,
    ) -> Checked<()> {
        match into {
            Some(target) => before.extend(self.set_made(target, first, target)?),
            None => before.push(StmtKind::Expr(first)),
        }
        Ok(())
    }

    fn lent_until(
        &mut self,
        local: LocalId,
        before: Vec<StmtKind>,
        ends: Ends,
        inside: Inside<'a>,
    ) -> Checked<Vec<Stmt>> {
        let span = self.locals[large(local.0)].span;
        let mut all = self.ended(before, ends, inside, span)?;
        all.push(Stmt { kind: StmtKind::Delete(local), span });
        Ok(all)
    }

    fn lent_waiting(
        &mut self,
        (read, local, gives): (ExprId, LocalId, Type),
        (mut before, swallows): (Vec<StmtKind>, bool),
        into: Option<ast::ExprId>,
        inside: Inside<'a>,
    ) -> Checked<Vec<Stmt>> {
        let span = self.tree[read].span;
        let Type::Raw(of) = gives else {
            return Err(Failed);
        };
        let step = self.method_of(read, methods::STEP).ok_or(Failed)?;
        let entered = self.world.library_for(functions::ENTERED_WAIT, vec![(*of).clone()])?;
        let first = self.send(step, read, Vec::new(), span)?;
        let first = self.waited_step(first, read, span)?;
        let first = self.send(entered, read, vec![first], span)?;
        self.given_to(into, first, &mut before)?;
        let (caught, error) = self.caught_error(span)?;
        let thrown = self.world.library_for(functions::THROWN_INTO, vec![(*of).clone()])?;
        let thrown = self.send(thrown, read, vec![error], span)?;
        let thrown = self.waited_step(thrown, read, span)?;
        let failed = vec![StmtKind::Expr(self.library(functions::THROWN_WAIT, vec![thrown], span)?)];
        let failed = self.never_passed(failed, swallows, span)?;
        let last = self.send(step, read, Vec::new(), span)?;
        let last = self.waited_step(last, read, span)?;
        let passed = vec![StmtKind::Expr(self.library(functions::LEFT_WAIT, vec![last], span)?)];
        self.lent_until(local, before, Ends { failed, caught, passed, swallows, is_outside: false }, inside)
    }

    pub(super) fn lends_out(&mut self, made: ExprId, span: Span) -> Vec<StmtKind> {
        let of = Type::Raw(Arc::new(self.of(made)));
        let mut out = Vec::new();
        let read = self.held_first(made, &mut out);
        let at = self.add(ExprKind::Refer(read, Mode::Change), of, span);
        self.may_change();
        out.push(StmtKind::Yield(Some(at), None));
        out
    }

    pub(crate) fn is_exit_class(&self, id: ast::ExprId) -> bool {
        let func = self.world.func(self.id);
        let named = func.decl.filter(|_| is_exit(&func.name)).and_then(|decl| decl.params.get(1));
        matches!((&self.exprs[id].kind, named), (Ast::Name(name), Some(param)) if *name == param.name)
    }
}
