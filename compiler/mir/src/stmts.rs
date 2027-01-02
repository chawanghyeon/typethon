use types::syntax::diagnostics::{Span, large};
use types::{ExprId, ExprKind, Handler, Hold, LocalId, Stmt, StmtKind, Type};

use crate::build::{Around, Builder};
use crate::{BlockId, End, Operand, Place, Root, StepKind, Value};

impl<'a> Builder<'a> {
    pub(crate) fn stmts(&mut self, body: &'a [Stmt]) {
        for (at, stmt) in body.iter().enumerate() {
            let is_loop = matches!(stmt.kind, StmtKind::While(..) | StmtKind::Finally(..));
            let ends = body[at + 1..].iter().map_while(|next| match next.kind {
                StmtKind::Delete(local) if is_loop => Some(Around::Iterator(local)),
                _ => None,
            });
            let ends: Vec<Around> = ends.collect();
            let kept = self.around.len();
            self.around.extend(ends.into_iter().rev());
            let lasting = self.lasting.len();
            self.within(stmt.span, |builder| builder.stmt(stmt));
            if self.is_done_with(stmt) {
                let ended = self.lasting.split_off(lasting);
                ended.into_iter().rev().for_each(|local| self.drop_local(local, stmt.span));
            }
            if let StmtKind::Set(local, id) = stmt.kind
                && self.classes().is_iterator(&self.tree[id].of)
            {
                let kept = self.lasting[lasting.min(self.lasting.len())..].iter();
                let kept: Vec<LocalId> = kept.copied().filter(|one| *one != local).collect();
                self.read_by.insert(local, kept);
            }
            self.around.truncate(kept);
        }
    }

    fn end_iterator(&mut self, local: LocalId, span: Span) -> Vec<LocalId> {
        self.step(StepKind::Drop(Place::local(local)), span);
        let lends = self.referred.iter().any(|(_, value)| self.comes_from(*value, local));
        let read = self.read_by.get(&local).filter(|_| !lends).cloned().unwrap_or_default();
        read.iter().rev().for_each(|one| self.drop_local(*one, span));
        read
    }

    fn comes_from(&self, value: ExprId, from: LocalId) -> bool {
        match &self.tree[value].kind {
            ExprKind::Local(local) => *local == from,
            ExprKind::Copy(of)
            | ExprKind::Into(of)
            | ExprKind::Member(of)
            | ExprKind::Refer(of, _)
            | ExprKind::Lend(of) => self.comes_from(*of, from),
            ExprKind::Call(_, args) => args.first().is_some_and(|first| self.comes_from(*first, from)),
            _ => false,
        }
    }

    pub(crate) fn inner(&mut self, body: &'a [Stmt]) {
        self.depth += 1;
        self.stmts(body);
        self.depth -= 1;
    }

    fn is_done_with(&self, stmt: &Stmt) -> bool {
        let (StmtKind::Set(_, id) | StmtKind::Expr(id)) = &stmt.kind else {
            return false;
        };
        if self.depth > 0 {
            return false;
        }
        let of = &self.tree[*id].of;
        let is_held =
            matches!(stmt.kind, StmtKind::Set(local, _) if self.locals[large(local.0)].hold == Hold::Ref);
        !is_held && !self.may_borrow(of)
    }

    pub(crate) fn may_borrow(&self, of: &Type) -> bool {
        let classes = self.classes();
        let is_function = of.members().iter().any(|one| match one {
            Type::Func(_) => true,
            one => one.class().is_some_and(|class| classes[class].is_function),
        });
        is_function || classes.borrows(of) || classes.is_iterator(of)
    }

    fn stmt(&mut self, stmt: &'a Stmt) {
        let span = stmt.span;
        match &stmt.kind {
            StmtKind::Expr(id) => self.done(*id),
            StmtKind::Set(local, id) | StmtKind::Refer(local, id) => {
                let local = self.part(*local, (*id, true));
                if self.locals[large(local.0)].hold != Hold::Ref {
                    return self.bind_held(local, *id, span);
                }
                self.referred.push((local, *id));
                let (kept, ended, used) = (self.temps.len(), self.ended_here.len(), self.used.len());
                self.refer_into(local, *id);
                self.temps.truncate(kept);
                self.used.truncate(used);
                self.ended_here.truncate(ended);
            }
            StmtKind::Store(into, id) => self.store(*into, *id, span),
            StmtKind::Delete(local) => {
                let read = self.end_iterator(*local, span);
                self.ended_here.extend(read);
                self.ended_here.push(*local);
            }
            StmtKind::Return(value) => self.returned(*value, span),
            StmtKind::Yield(value, from) => self.yielded(*value, *from, span),
            StmtKind::Break | StmtKind::Continue => self.jump(matches!(stmt.kind, StmtKind::Break), span),
            _ => self.nested(stmt),
        }
    }

    fn bind_held(&mut self, local: LocalId, id: ExprId, span: Span) {
        let used = self.used.len();
        self.bind_address(local, id, span);
        if self.may_borrow(&self.tree[id].of) {
            let held = &self.used[used..];
            self.ended_here.retain(|ended| !held.contains(ended));
        }
    }

    fn nested(&mut self, stmt: &'a Stmt) {
        match &stmt.kind {
            StmtKind::If(test, then, other) => self.if_stmt(*test, then, other),
            StmtKind::Enters => self.enters = true,
            StmtKind::While(test, body, other) => self.while_stmt(*test, body, other),
            StmtKind::For(range, body, other) => self.for_stmt(range, (body, other), stmt.span),
            StmtKind::Try(body, handlers, other) => self.try_stmt(body, handlers, other, stmt.span),
            StmtKind::Raise(id) => self.raise(*id, stmt.span),
            StmtKind::RaiseAgain(local) => {
                let error = Operand::Move(Place::local(*local));
                self.leave(End::Raise(error, self.unwind), crate::build::NOWHERE);
            }
            StmtKind::Finally(body, last) => self.finally(body, last, stmt.span),
            _ => {}
        }
    }

    fn raise(&mut self, id: ExprId, span: Span) {
        let error = match self.tree[id].kind {
            ExprKind::Local(local) if self.is_hidden(local) => Operand::Move(Place::local(local)),
            _ => self.given(id, types::Mode::Keep),
        };
        self.leave(End::Raise(error, self.unwind), span);
    }

    fn is_hidden(&self, local: LocalId) -> bool {
        let local = &self.locals[large(local.0)];
        local.name.is_empty() && local.hold == Hold::Own
    }

    fn reads(&self, value: ExprId, place: ExprId) -> bool {
        value == place
            || match &self.tree[value].kind {
                ExprKind::Binary(_, left, _) => self.reads(*left, place),
                ExprKind::Copy(of) | ExprKind::Into(of) | ExprKind::Refer(of, _) | ExprKind::Lend(of) => {
                    self.reads(*of, place)
                }
                ExprKind::Call(_, args) | ExprKind::Virtual(_, args) => {
                    args.first().is_some_and(|first| self.reads(*first, place))
                }
                _ => false,
            }
    }

    fn store(&mut self, into: ExprId, id: ExprId, span: Span) {
        let mark = self.mark();
        let made = self.operand(id);
        let made = self.settled(made, id);
        let mut place = self.place_or_temp(into);
        if self.reads(id, into) {
            place = self.held_first(place, mark);
        }
        self.replace(&place, made, span);
    }

    pub(crate) fn assign(&mut self, into: &Place, id: ExprId, span: Span) {
        if self.tree[id].of == Type::Never {
            return self.done(id);
        }
        let made = self.operand(id);
        self.replace(into, made, span);
    }

    pub(crate) fn replace(&mut self, into: &Place, made: Operand, span: Span) {
        let of = self.kind(into);
        let is_first =
            self.is_start && matches!(into, Place { root: Root::Global(_), path } if path.is_empty());
        let is_seen = matches!(into.root, Root::Global(_)) && self.program.copied.ends(&of);
        if !is_first && is_seen {
            let old = self.temp(of, span);
            self.set(old, Value::Use(Operand::Peek(into.clone())), span);
        } else if !is_first && self.classes().needs_drop(&of) {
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
        let is_made = value.is_some_and(|id| match self.tree[id].kind {
            ExprKind::Local(local) => self.makes == Some(local),
            _ => false,
        });
        if is_made {
            self.leave_to(0, span);
        }
        match (value, self.answer) {
            (Some(id), Some(answer)) if self.lends => self.refer_into(answer, id),
            (Some(id), Some(answer)) => match self.last_read(id) {
                Some(place) => self.set(answer, Value::Use(Operand::Move(place)), span),
                None => self.assign(&Place::local(answer), id, span),
            },
            (Some(id), None) => self.done(id),
            (None, _) => {}
        }
        let temps = std::mem::take(&mut self.temps);
        self.temps.clone_from(&temps);
        self.drop_temps(span);
        self.temps = temps;
        if !is_made {
            self.leave_to(0, span);
        }
        self.leave(End::Goto(self.exit), span);
    }

    fn last_read(&self, id: ExprId) -> Option<Place> {
        let expr = &self.tree[id];
        let ExprKind::Local(local) = expr.kind else {
            return None;
        };
        let local = self.part(local, (id, false));
        let runs_after = self.around.iter().any(|around| matches!(around, Around::Finally { .. }));
        let is_counted = self.classes().is_shared(&expr.of) && self.classes().needs_drop(&expr.of);
        let is_owned = self.locals[large(local.0)].hold == Hold::Own;
        (is_counted && is_owned && !runs_after).then(|| Place::local(local))
    }

    fn yielded(&mut self, value: Option<ExprId>, from: Option<LocalId>, span: Span) {
        let value = value.map(|id| {
            let made = self.operand(id);
            self.settled(made, id)
        });
        let (next, closing) = (self.block(), self.block());
        self.end_into(End::Yield { value, next, unwind: closing }, span, closing);
        if let Some(from) = from {
            self.drop_local(from, crate::build::NOWHERE);
        }
        self.fail(self.program.fails.closed, crate::build::NOWHERE);
        self.enter(next);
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
            if let Around::Iterator(local) = &around {
                self.end_iterator(*local, span);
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
            _ => None,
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
        let known = self.ended_here.len();
        self.stmts(body);
        let ended = self.ended_here.split_off(known);
        self.around.truncate(kept - 1);
        self.unwind = outer;
        self.stmts(then);
        self.end_into(End::Goto(after), span, landing);
        let is_iterator = |local: &&LocalId| self.classes().is_iterator(&self.locals[large(local.0)].kind);
        let (first, then): (Vec<LocalId>, Vec<LocalId>) = ended.iter().rev().partition(is_iterator);
        first.into_iter().chain(then).for_each(|local| self.drop_local(local, span));
        self.ended_here.extend(ended);
        (outer, after)
    }

    fn try_stmt(&mut self, body: &'a [Stmt], handlers: &'a [Handler], other: &'a [Stmt], span: Span) {
        let (outer, after) = self.guarded(body, other, span);
        for handler in handlers {
            let (runs, next) = (self.block(), self.block());
            let test = self.hidden(Type::Bool, span);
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
