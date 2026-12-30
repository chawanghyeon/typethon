use types::syntax::diagnostics::{Span, large};
use types::syntax::{Binary, Compare, Literal, Unary};
use types::{ExprId, ExprKind, FuncId, LocalId, Type};

use crate::build::Builder;
use crate::{End, Operand, StepKind, Value};

const TOO_BIG: &str = "integer result does not fit in 64 bits";

impl Builder<'_> {
    pub(crate) fn operand(&mut self, id: ExprId) -> Operand {
        self.value(id).unwrap_or(Operand::Constant(Literal::None))
    }

    pub(crate) fn value(&mut self, id: ExprId) -> Option<Operand> {
        let expr = &self.tree[id];
        match &expr.kind {
            ExprKind::Literal(value) => Some(Operand::Constant(value.clone())),
            ExprKind::Local(local) => {
                let is_named = !self.locals[large(local.0)].name.is_empty();
                if is_named {
                    self.step(StepKind::Read(*local), expr.span);
                }
                Some(Operand::Local(*local))
            }
            ExprKind::Set(local, value, then) => {
                self.value_into(*local, *value);
                self.value(*then)
            }
            ExprKind::Then(all) => {
                let mut last = None;
                for one in all {
                    last = self.value(*one);
                }
                last
            }
            ExprKind::Call(func, args) => self.call(*func, args, id),
            _ => {
                let into = self.hidden(expr.of.clone(), expr.span);
                self.value_into(into, id);
                Some(Operand::Local(into))
            }
        }
    }

    fn call(&mut self, func: FuncId, args: &[ExprId], id: ExprId) -> Option<Operand> {
        let expr = &self.tree[id];
        let args = args.iter().map(|arg| self.operand(*arg)).collect();
        let into = (expr.of != Type::None).then(|| self.hidden(expr.of.clone(), expr.span));
        let next = self.block();
        self.end_into(End::Call { func, args, into, next }, expr.span, next);
        into.map(Operand::Local)
    }

    pub(crate) fn value_into(&mut self, into: LocalId, id: ExprId) {
        let expr = &self.tree[id];
        let span = expr.span;
        match &expr.kind {
            ExprKind::And(..) | ExprKind::Or(..) => self.decided(id, into),
            ExprKind::Choice(test, then, other) => {
                self.forked(*test, |builder, holds| {
                    builder.value_into(into, if holds { *then } else { *other });
                });
            }
            ExprKind::Binary(op, left, right) => {
                let (left, right) = (self.operand(*left), self.operand(*right));
                self.binary(*op, (left, right), into, span);
            }
            ExprKind::Unary(Unary::Neg, of) if expr.of == Type::Int => {
                let of = self.operand(*of);
                self.checked(Binary::Sub, (Self::number(0), of), into, span);
            }
            _ => {
                let value = self.simple(id);
                self.set(into, value, span);
            }
        }
    }

    fn simple(&mut self, id: ExprId) -> Value {
        match &self.tree[id].kind {
            ExprKind::Global(at) => Value::Global(*at),
            ExprKind::Unary(op, of) => Value::Unary(*op, self.operand(*of)),
            ExprKind::Compare(op, left, right) => {
                let (left, right) = (self.operand(*left), self.operand(*right));
                Value::Compare(*op, left, right)
            }
            ExprKind::Convert(of) => Value::Convert(self.operand(*of)),
            _ => Value::Use(self.operand(id)),
        }
    }

    fn decided(&mut self, id: ExprId, into: LocalId) {
        let span = self.tree[id].span;
        self.forked(id, |builder, holds| {
            builder.set(into, Value::Use(Operand::Constant(Literal::Bool(holds))), span);
        });
    }

    fn binary(&mut self, op: Binary, sides: (Operand, Operand), into: LocalId, span: Span) {
        let is_float = self.locals[large(into.0)].kind == Type::Float;
        let (left, right) = sides;
        match op {
            Binary::Add | Binary::Sub | Binary::Mul if !is_float && self.is_int(into) => {
                return self.checked(op, (left, right), into, span);
            }
            Binary::Div => self.not_zero(&right, Literal::Float(0.0), "float division by zero", span),
            Binary::FloorDiv => {
                self.not_zero(&right, Literal::Int(0), "integer division or modulo by zero", span);
                self.fits_division(&left, &right, span);
            }
            Binary::Mod => self.not_zero(&right, Literal::Int(0), "integer modulo by zero", span),
            _ => {}
        }
        self.set(into, Value::Binary(op, left, right), span);
    }

    fn is_int(&self, local: LocalId) -> bool {
        self.locals[large(local.0)].kind == Type::Int
    }

    fn unless(&mut self, value: Value, (name, message): (&str, &str), span: Span) {
        let failed = self.hidden(Type::Bool, span);
        self.set(failed, value, span);
        self.raise_if(failed, (name, message), span);
    }

    fn raise_if(&mut self, failed: LocalId, (name, message): (&str, &str), span: Span) {
        let (raises, goes) = (self.block(), self.block());
        self.end_into(End::Branch(Operand::Local(failed), raises, goes), span, raises);
        self.raise(name, message, span);
        self.enter(goes);
    }

    fn not_zero(&mut self, right: &Operand, zero: Literal, message: &str, span: Span) {
        let is_zero = match right {
            Operand::Constant(value) => *value == zero,
            Operand::Local(_) => true,
        };
        if is_zero {
            let test = Value::Compare(Compare::Eq, right.clone(), Operand::Constant(zero));
            self.unless(test, ("ZeroDivisionError", message), span);
        }
    }

    fn fits_division(&mut self, left: &Operand, right: &Operand, span: Span) {
        if matches!(right, Operand::Constant(Literal::Int(n)) if *n != -1) {
            return;
        }
        let test = |of: &Operand, n: i64| Value::Compare(Compare::Eq, of.clone(), Self::number(n));
        let (least, minus) = (self.hidden(Type::Bool, span), self.hidden(Type::Bool, span));
        self.set(least, test(left, i64::MIN), span);
        self.set(minus, test(right, -1), span);
        let both = Value::Binary(Binary::BitAnd, Operand::Local(least), Operand::Local(minus));
        self.unless(both, ("OverflowError", TOO_BIG), span);
    }

    fn checked(&mut self, op: Binary, (left, right): (Operand, Operand), into: LocalId, span: Span) {
        let failed = self.hidden(Type::Bool, span);
        let result = self.hidden(Type::Int, span);
        self.step(StepKind::Checked { op, left, right, into: result, failed }, span);
        self.raise_if(failed, ("OverflowError", TOO_BIG), span);
        self.set(into, Value::Use(Operand::Local(result)), span);
    }
}
