use types::syntax::diagnostics::Span;
use types::syntax::{Binary, Compare, Literal, Unary};
use types::{ExprId, ExprKind, Limit, Range, Stmt, Type};

use crate::build::{Around, Builder};
use crate::{BlockId, End, Operand, Value};

impl Builder<'_> {
    pub(crate) fn if_stmt(&mut self, test: ExprId, then: &[Stmt], other: &[Stmt]) {
        self.forked(test, |builder, holds| builder.stmts(if holds { then } else { other }));
    }

    pub(crate) fn forked(&mut self, test: ExprId, mut side: impl FnMut(&mut Self, bool)) {
        let span = self.tree[test].span;
        let (yes, no, after) = (self.block(), self.block(), self.block());
        self.branch(test, yes, no);
        for (block, holds) in [(yes, true), (no, false)] {
            self.enter(block);
            side(self, holds);
            self.end(End::Goto(after), span);
        }
        self.enter(after);
    }

    pub(crate) fn while_stmt(&mut self, test: ExprId, body: &[Stmt], other: &[Stmt]) {
        let span = self.tree[test].span;
        let (head, inside, ended, after) = (self.block(), self.block(), self.block(), self.block());
        self.end_into(End::Goto(head), span, head);
        self.branch(test, inside, ended);
        self.looped(inside, body, Around { again: head, out: after });
        self.otherwise(head, (ended, other, after), span);
    }

    fn otherwise(&mut self, head: BlockId, (ended, other, after): (BlockId, &[Stmt], BlockId), span: Span) {
        self.end_into(End::Goto(head), span, ended);
        self.stmts(other);
        self.end_into(End::Goto(after), span, after);
    }

    fn looped(&mut self, inside: BlockId, body: &[Stmt], around: Around) {
        self.enter(inside);
        self.loops.push(around);
        self.stmts(body);
        self.loops.pop();
    }

    pub(crate) fn for_stmt(&mut self, range: &Range, (body, other): (&[Stmt], &[Stmt]), span: Span) {
        let start = self.operand(range.start);
        let start = self.kept(start, span);
        let step = self.operand(range.step);
        let step = self.kept(step, span);
        let (first, limit, test) = match range.limit {
            Limit::Stop { at, up } => {
                let stop = self.operand(at);
                (start.clone(), stop, if up { Compare::Less } else { Compare::More })
            }
            Limit::Count(count) => (Self::number(0), self.operand(count), Compare::Less),
        };
        let counts = matches!(range.limit, Limit::Count(_));
        let at = self.hidden(Type::Int, span);
        let limit = self.kept(limit, span);
        self.set(at, Value::Use(first), span);
        let (head, inside, next) = (self.block(), self.block(), self.block());
        let (ended, after) = (self.block(), self.block());
        self.end_into(End::Goto(head), span, head);
        let going = self.hidden(Type::Bool, span);
        self.set(going, Value::Compare(test, Operand::Local(at), limit), span);
        self.end_into(End::Branch(Operand::Local(going), inside, ended), span, inside);
        if counts {
            let offset = self.hidden(Type::Int, span);
            self.set(offset, Value::Binary(Binary::Mul, Operand::Local(at), step.clone()), span);
            self.set(range.target, Value::Binary(Binary::Add, start, Operand::Local(offset)), span);
        } else {
            self.set(range.target, Value::Use(Operand::Local(at)), span);
        }
        self.looped(inside, body, Around { again: next, out: after });
        self.end_into(End::Goto(next), span, next);
        let by = if counts { Self::number(1) } else { step };
        self.set(at, Value::Binary(Binary::Add, Operand::Local(at), by), span);
        self.otherwise(head, (ended, other, after), span);
    }

    fn kept(&mut self, value: Operand, span: Span) -> Operand {
        if matches!(value, Operand::Constant(_)) {
            return value;
        }
        let local = self.hidden(Type::Int, span);
        self.set(local, Value::Use(value), span);
        Operand::Local(local)
    }

    pub(crate) fn branch(&mut self, test: ExprId, yes: BlockId, no: BlockId) {
        let expr = &self.tree[test];
        match &expr.kind {
            ExprKind::Literal(Literal::Bool(known)) => {
                self.end(End::Goto(if *known { yes } else { no }), expr.span)
            }
            ExprKind::Unary(Unary::Not, of) => self.branch(*of, no, yes),
            ExprKind::And(left, right) => {
                let middle = self.block();
                self.branch(*left, middle, no);
                self.end_into_branch(middle, *right, (yes, no));
            }
            ExprKind::Or(left, right) => {
                let middle = self.block();
                self.branch(*left, yes, middle);
                self.end_into_branch(middle, *right, (yes, no));
            }
            _ => {
                let test = self.operand(test);
                self.end(End::Branch(test, yes, no), expr.span);
            }
        }
    }

    fn end_into_branch(&mut self, middle: BlockId, test: ExprId, (yes, no): (BlockId, BlockId)) {
        self.enter(middle);
        self.branch(test, yes, no);
    }
}
