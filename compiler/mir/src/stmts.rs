use types::syntax::diagnostics::Span;
use types::{ExprId, Handler, Hold, LocalId, Stmt, StmtKind};

use crate::build::{Around, Builder};
use crate::{BlockId, End, Operand, Place, Root, StepKind, Value};

impl<'a> Builder<'a> {
    pub(crate) fn stmts(&mut self, body: &'a [Stmt]) {
        for stmt in body {
            self.within(stmt.span, |builder| builder.stmt(stmt));
        }
    }

    fn stmt(&mut self, stmt: &'a Stmt) {
        let span = stmt.span;
        match &stmt.kind {
            StmtKind::Expr(id) => self.done(*id),
            StmtKind::Set(local, id) => self.assign(&Place::local(*local), *id, span),
            StmtKind::Refer(local, id) => {
                let kept = self.temps.len();
                self.refer_into(*local, *id);
                self.temps.truncate(kept);
            }
            StmtKind::Store(into, id) => self.store(*into, *id, span),
            StmtKind::Delete(local) => {
                let of = self.locals[types::syntax::diagnostics::large(local.0)].kind.clone();
                let into = self.temp(of, span);
                self.set(into, Value::Use(Operand::Move(Place::local(*local))), span);
            }
            StmtKind::Return(value) => self.returned(*value, span),
            StmtKind::Raise(id) => {
                let error = self.operand(*id);
                self.leave(End::Raise(error, self.unwind), span);
            }
            StmtKind::RaiseAgain(local) => {
                let error = Operand::Move(Place::local(*local));
                self.leave(End::Raise(error, self.unwind), crate::build::NOWHERE);
            }
            StmtKind::Break | StmtKind::Continue => self.jump(matches!(stmt.kind, StmtKind::Break), span),
            _ => self.nested(stmt),
        }
    }

    fn nested(&mut self, stmt: &'a Stmt) {
        match &stmt.kind {
            StmtKind::If(test, then, other) => self.if_stmt(*test, then, other),
            StmtKind::While(test, body, other) => self.while_stmt(*test, body, other),
            StmtKind::For(range, body, other) => self.for_stmt(range, (body, other), stmt.span),
            StmtKind::Try(body, handlers, other) => self.try_stmt(body, handlers, other, stmt.span),
            StmtKind::Finally(body, last) => self.finally(body, last, stmt.span),
            _ => {}
        }
    }

    fn store(&mut self, into: ExprId, id: ExprId, span: Span) {
        let made = self.operand(id);
        let made = self.settled(made, id);
        let place = self.place_or_temp(into);
        self.replace(&place, made, span);
    }

    pub(crate) fn assign(&mut self, into: &Place, id: ExprId, span: Span) {
        let made = self.operand(id);
        self.replace(into, made, span);
    }

    fn replace(&mut self, into: &Place, made: Operand, span: Span) {
        let of = self.kind(into);
        let is_first =
            self.is_start && matches!(into, Place { root: Root::Global(_), path } if path.is_empty());
        if !is_first && self.classes().needs_drop(&of) {
            self.step(StepKind::Drop(into.clone()), span);
        }
        self.step(StepKind::Set(into.clone(), Value::Use(made)), span);
    }

    fn settled(&mut self, made: Operand, id: ExprId) -> Operand {
        let expr = &self.tree[id];
        match made {
            Operand::Copy(_) => {
                let into = self.temp(expr.of.clone(), expr.span);
                self.set(into, Value::Use(made), expr.span);
                Operand::Move(Place::local(into))
            }
            other => other,
        }
    }

    fn returned(&mut self, value: Option<ExprId>, span: Span) {
        match (value, self.answer) {
            (Some(id), Some(answer)) if self.lends => self.refer_into(answer, id),
            (Some(id), Some(answer)) => self.assign(&Place::local(answer), id, span),
            (Some(id), None) => self.done(id),
            (None, _) => {}
        }
        let temps = std::mem::take(&mut self.temps);
        self.temps.clone_from(&temps);
        self.drop_temps(span);
        self.temps = temps;
        self.leave_to(0, span);
        self.leave(End::Goto(self.exit), span);
    }

    fn leave_to(&mut self, kept: usize, span: Span) {
        let outer = self.unwind;
        let mut left = Vec::new();
        while self.around.len() > kept {
            let Some(around) = self.around.pop() else { break };
            if let Around::Finally { last, unwind } = &around {
                self.unwind = *unwind;
                self.stmts(last);
            }
            left.push(around);
        }
        self.around.extend(left.into_iter().rev());
        self.unwind = outer;
        let after = self.block();
        self.end_into(End::Goto(after), span, after);
    }

    fn jump(&mut self, leaves: bool, span: Span) {
        let found = self.around.iter().enumerate().rev().find_map(|(at, around)| match around {
            Around::Loop { again, out } => Some((at, if leaves { *out } else { *again })),
            Around::Finally { .. } => None,
        });
        if let Some((at, to)) = found {
            self.leave_to(at + 1, span);
            self.leave(End::Goto(to), span);
        }
    }

    fn guarded(&mut self, body: &'a [Stmt], then: &'a [Stmt], span: Span) -> (BlockId, BlockId) {
        self.guarded_until(body, (usize::MAX, then), span)
    }

    fn guarded_until(
        &mut self,
        body: &'a [Stmt],
        (kept, then): (usize, &'a [Stmt]),
        span: Span,
    ) -> (BlockId, BlockId) {
        let (landing, after) = (self.block(), self.block());
        let outer = std::mem::replace(&mut self.unwind, landing);
        self.stmts(body);
        self.around.truncate(kept - 1);
        self.unwind = outer;
        self.stmts(then);
        self.end_into(End::Goto(after), span, landing);
        (outer, after)
    }

    fn try_stmt(&mut self, body: &'a [Stmt], handlers: &'a [Handler], other: &'a [Stmt], span: Span) {
        let (outer, after) = self.guarded(body, other, span);
        for handler in handlers {
            let (runs, next) = (self.block(), self.block());
            let test = self.hidden(types::Type::Bool, span);
            self.set(test, Value::Raised(handler.classes.clone()), span);
            self.end_into(End::Branch(Operand::Peek(Place::local(test)), runs, next), span, runs);
            self.caught(handler.caught, span);
            self.stmts(&handler.body);
            self.drop_local(handler.caught, span);
            self.end_into(End::Goto(after), span, next);
        }
        self.end_into(End::Goto(outer), span, after);
    }

    fn caught(&mut self, into: LocalId, span: Span) {
        self.drop_local(into, span);
        self.set(into, Value::Take, span);
    }

    fn finally(&mut self, body: &'a [Stmt], last: &'a [Stmt], span: Span) {
        self.around.push(Around::Finally { last, unwind: self.unwind });
        let kept = self.around.len();
        let (outer, after) = self.guarded_until(body, (kept, last), span);
        let error = self.made(self.program.error.clone(), Hold::Own, span);
        self.caught(error, span);
        self.stmts(last);
        self.end_into(End::Raise(Operand::Move(Place::local(error)), outer), crate::build::NOWHERE, after);
    }

    pub(crate) fn looped(&mut self, inside: BlockId, body: &'a [Stmt], (again, out): (BlockId, BlockId)) {
        self.enter(inside);
        self.around.push(Around::Loop { again, out });
        self.stmts(body);
        self.around.pop();
    }
}
