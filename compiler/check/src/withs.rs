use std::collections::BTreeSet;
use std::sync::Arc;

use types::syntax::diagnostics::{Code, Span};
use types::syntax::{self as ast, ExprKind as Ast, Literal, Name};
use types::{ExprId, ExprKind, FuncId, Handler, LocalId, Mode, Stmt, StmtKind, Type};

use crate::context::{FnCx, names_in, stored};
use crate::{Checked, Failed};

pub(crate) const EXIT: &str = "__exit__";

type Held = (ExprId, FuncId);
type Item = (ast::ExprId, Option<ast::ExprId>);

struct Ends {
    failed: Vec<StmtKind>,
    caught: LocalId,
    passed: Vec<StmtKind>,
    swallows: bool,
}

fn placed(all: Vec<StmtKind>, span: Span) -> Vec<Stmt> {
    all.into_iter().map(|kind| Stmt { kind, span }).collect()
}

impl<'a> FnCx<'_, 'a> {
    pub(crate) fn within(
        &mut self,
        items: &'a [Item],
        body: &'a [ast::Stmt],
        span: Span,
    ) -> Checked<Vec<Stmt>> {
        let Some(((of, into), rest)) = items.split_first() else {
            return Ok(self.block(body));
        };
        let at = self.exprs[*of].span;
        let made = self.iterating(*of)?;
        let of_made = self.of(made);
        if self.world.iterated(&of_made).is_some_and(|(gives, _)| matches!(gives, Type::Raw(_))) {
            return self.lent_by(made, *into, (rest, body), at);
        }
        let (enter, exit) = self.managed(made, at)?;
        let gives_itself = self.world.gives_itself(enter);
        let is_new = self.spot(made).is_none();
        let own = into.filter(|_| is_new && gives_itself).and_then(|into| self.new_name(into));
        if let Some((name, into)) = own {
            let local = self.bind(&name, of_made.clone(), into);
            let read = self.add(ExprKind::Local(local), of_made, at);
            let entered = self.send(enter, read, Vec::new(), at)?;
            let before = vec![StmtKind::Set(local, made), StmtKind::Expr(entered)];
            return self.guarded(before, (read, exit), (rest, body), span);
        }
        let mut before = Vec::new();
        let read = self.manager(made, (*of, body), &mut before);
        let entered = self.send(enter, read, Vec::new(), at)?;
        match into {
            Some(into) if !gives_itself => before.extend(self.set_made(*into, entered, *of)?),
            Some(into) => {
                before.push(StmtKind::Expr(entered));
                before.extend(self.set_made(*into, read, *of)?);
            }
            None => before.push(StmtKind::Expr(entered)),
        }
        self.guarded(before, (read, exit), (rest, body), span)
    }

    fn managed(&mut self, made: ExprId, at: Span) -> Checked<(FuncId, FuncId)> {
        let missing = match (self.method_of(made, "__enter__"), self.method_of(made, EXIT)) {
            (Some(enter), Some(exit)) => return Ok((enter, exit)),
            (None, _) => "__enter__",
            _ => EXIT,
        };
        let of = self.of(made);
        let text = format!(
            "`with` takes an object that has `__enter__` and `__exit__`, and {of} has no `{missing}`"
        );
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

    fn caught_error(&mut self, span: Span) -> Checked<(LocalId, ExprId)> {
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

    fn exits(&mut self, (read, exit): Held, error: Option<ExprId>, span: Span) -> Checked<ExprId> {
        let count = self.world.func(exit).params.as_ref().ok_or(Failed)?.len();
        let mut made = Vec::new();
        for _ in 1..count {
            made.push(match error {
                Some(error) => error,
                None => self.literal(&Literal::None, span)?,
            });
        }
        self.send(exit, read, made, span)
    }

    fn guarded(
        &mut self,
        before: Vec<StmtKind>,
        held: Held,
        inside: (&'a [Item], &'a [ast::Stmt]),
        span: Span,
    ) -> Checked<Vec<Stmt>> {
        let (caught, error) = self.caught_error(span)?;
        let answer = self.exits(held, Some(error), span)?;
        let swallows = !matches!(self.of(answer), Type::None);
        let again = StmtKind::RaiseAgain(caught);
        let failed = if swallows {
            let answer = self.truth(answer)?;
            vec![StmtKind::If(answer, Vec::new(), placed(vec![again], span))]
        } else {
            vec![StmtKind::Expr(answer), again]
        };
        let passed = vec![StmtKind::Expr(self.exits(held, None, span)?)];
        self.ended(before, Ends { failed, caught, passed, swallows }, inside, span)
    }

    fn ended(
        &mut self,
        mut before: Vec<StmtKind>,
        ends: Ends,
        (rest, body): (&'a [Item], &'a [ast::Stmt]),
        span: Span,
    ) -> Checked<Vec<Stmt>> {
        self.may_change();
        let base = self.error_class()?;
        let known = self.narrowed.clone();
        let body = self.within(rest, body, span)?;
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
        let handler = Handler { classes: vec![base], caught: ends.caught, body: placed(failed, span) };
        let tried = StmtKind::Try(body, vec![handler], Vec::new());
        let last = StmtKind::If(over, Vec::new(), placed(ends.passed, span));
        before.push(StmtKind::Finally(placed(vec![tried], span), placed(vec![last], span)));
        Ok(placed(before, span))
    }

    fn lent_by(
        &mut self,
        made: ExprId,
        into: Option<ast::ExprId>,
        inside: (&'a [Item], &'a [ast::Stmt]),
        span: Span,
    ) -> Checked<Vec<Stmt>> {
        let (local, read) = self.kept(made);
        let mut before = vec![StmtKind::Set(local, made)];
        let (gives, result) = self.world.iterated(&self.of(read)).ok_or(Failed)?;
        let Type::Raw(gives) = gives else {
            return Err(Failed);
        };
        let of = [(*gives).clone(), result];
        let asked = |cx: &mut Self, name: &str, args: Vec<ExprId>| {
            let func = cx.world.library_for(name, of.to_vec())?;
            cx.send(func, read, args, span)
        };
        let first = asked(self, "entered", Vec::new())?;
        match into {
            Some(target) => before.extend(self.set_made(target, first, target)?),
            None => before.push(StmtKind::Expr(first)),
        }
        let (caught, error) = self.caught_error(span)?;
        let failed = vec![StmtKind::Expr(asked(self, "left_by", vec![error])?)];
        let passed = vec![StmtKind::Expr(asked(self, "left", Vec::new())?)];
        let mut all = self.ended(before, Ends { failed, caught, passed, swallows: true }, inside, span)?;
        all.push(Stmt { kind: StmtKind::Delete(local), span });
        Ok(all)
    }

    pub(crate) fn lends_out(&mut self, made: ExprId, span: Span) -> Vec<StmtKind> {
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
        let named = func.decl.filter(|_| &*func.name == EXIT).and_then(|decl| decl.params.get(1));
        matches!((&self.exprs[id].kind, named), (Ast::Name(name), Some(param)) if *name == param.name)
    }
}
