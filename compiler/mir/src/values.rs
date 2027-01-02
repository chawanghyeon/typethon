use types::syntax::diagnostics::{Span, large};
use types::syntax::{Binary, Compare, Literal, Unary};
use types::{ExprId, ExprKind, FuncId, LocalId, Mode, Type};

use crate::build::Builder;
use crate::{Callee, End, Operand, Place, StepKind, Value};

type Sides = (Operand, Operand);

fn leaves_nothing(kind: &ExprKind, of: &Type) -> bool {
    match kind {
        ExprKind::Then(_) => true,
        ExprKind::Block(..) | ExprKind::Call(..) | ExprKind::Virtual(..) | ExprKind::Choice(..) => {
            *of == Type::Never
        }
        _ => false,
    }
}

impl<'a> Builder<'a> {
    pub(crate) fn done(&mut self, id: ExprId) {
        let expr = &self.tree[id];
        match &expr.kind {
            ExprKind::Call(..) | ExprKind::Virtual(..) if matches!(expr.of, Type::None | Type::Never) => {
                self.call(id, None);
            }
            ExprKind::Then(all) => all.iter().for_each(|one| self.done(*one)),
            ExprKind::Set(local, value, then) => {
                self.bind(*local, *value, expr.span);
                self.done(*then);
                let local = self.part(*local, (*value, true));
                if self.is_plain_owner(local) && self.locals[large(local.0)].name.is_empty() {
                    self.temps.push(local);
                }
            }
            ExprKind::Block(stmts, value) => {
                self.inner(stmts);
                self.done(*value);
            }
            ExprKind::Choice(test, then, other) => {
                self.forked(*test, |builder, holds| builder.done(if holds { *then } else { *other }));
            }
            _ => {
                self.place_or_temp(id);
            }
        }
    }

    pub(crate) fn call(&mut self, id: ExprId, into: Option<Place>) {
        let expr = &self.tree[id];
        let (callee, func, args) = match &expr.kind {
            ExprKind::Call(func, args) => (Callee::Direct(*func), *func, args),
            ExprKind::Virtual(func, args) => (Callee::Virtual(*func), *func, args),
            _ => return,
        };
        let (kept, made) = (self.temps.len(), self.used.len());
        let args = self.arguments((func, &expr.of), args);
        let next = self.block();
        let never = expr.of == Type::Never;
        self.end_into(End::Call { callee, args, into, next, unwind: self.unwind }, expr.span, next);
        if never {
            self.leave(End::Never, expr.span);
        } else if !self.lending(func) {
            let mut used = if self.may_borrow(&expr.of) { Vec::new() } else { self.used.split_off(made) };
            used.append(&mut self.temps.split_off(kept));
            used.into_iter().rev().for_each(|local| self.drop_local(local, expr.span));
        }
    }

    fn arguments(&mut self, (func, of): (FuncId, &Type), args: &[ExprId]) -> Vec<Operand> {
        let signature = &self.program.signatures[large(func.0)];
        let modes: Vec<Mode> = signature.params.iter().map(|param| param.mode).collect();
        let (lasts, captured) = (signature.yields || matches!(of, Type::To(_)), signature.captured);
        let is_native = signature.is_native;
        let may_enter = args.iter().any(|arg| self.classes().may_enter(&self.tree[*arg].of));
        let only_reads = !lasts && !may_enter && modes.iter().all(|mode| *mode == Mode::Read);
        let given = |builder: &mut Self, (arg, mode): (&ExprId, Mode)| {
            if (is_native || only_reads)
                && let Some(place) = builder.seen(*arg, mode, is_native)
            {
                return Operand::Peek(place);
            }
            let place = if lasts { builder.held_long(*arg, mode) } else { None };
            place.map_or_else(|| builder.given(*arg, mode), |place| Operand::Refer(place, mode))
        };
        self.in_order(args.iter().zip(modes), captured, given)
    }

    pub(crate) fn in_order<T>(
        &mut self,
        parts: impl Iterator<Item = T>,
        late: usize,
        mut how: impl FnMut(&mut Self, T) -> Operand,
    ) -> Vec<Operand> {
        let mut made = Vec::new();
        for part in parts {
            let operand = how(self, part);
            made.push((operand, self.mark()));
        }
        let mut out = Vec::new();
        while let Some((operand, mark)) = made.pop() {
            let is_late = made.len() < late;
            out.push(if is_late { operand } else { self.unchanged(operand, mark) });
        }
        out.reverse();
        out
    }

    pub(crate) fn value_into(&mut self, into: &Place, id: ExprId) {
        let expr = &self.tree[id];
        let span = expr.span;
        match &expr.kind {
            kind if leaves_nothing(kind, &expr.of) => self.done(id),
            kind @ (ExprKind::And(left, right) | ExprKind::Or(left, right)) => {
                self.decided((*left, *right), matches!(kind, ExprKind::Or(..)), into);
            }
            ExprKind::Choice(test, then, other) => {
                self.forked(*test, |builder, holds| {
                    let side = if holds { *then } else { *other };
                    builder.within(span, |builder| builder.value_into(into, side));
                });
            }
            ExprKind::Set(local, value, then) => {
                self.bind_for(*local, *value, &expr.of, span);
                self.value_into(into, *then);
            }
            ExprKind::Block(stmts, value) => {
                self.inner(stmts);
                self.value_into(into, *value);
            }
            ExprKind::Call(func, _) | ExprKind::Virtual(func, _) if !self.lending(*func) => {
                self.call(id, (expr.of != Type::None).then(|| into.clone()));
            }
            _ => self.computed(into, id),
        }
    }

    fn computed(&mut self, into: &Place, id: ExprId) {
        let expr = &self.tree[id];
        match &expr.kind {
            ExprKind::Binary(op, left, right) => {
                if let [left, right] = self.sides(*left, *right).as_slice() {
                    self.binary(*op, (left.clone(), right.clone()), into, expr.span);
                }
            }
            ExprKind::Unary(Unary::Neg, of) if expr.of == Type::Int => {
                let of = self.peeked(*of);
                self.checked(Binary::Sub, (Self::number(0), of), into, expr.span);
            }
            _ => {
                let value = match expr.kind {
                    ExprKind::Lend(of) if self.kind(into).lent().is_none() => self.into(of, &self.kind(into)),
                    _ => self.simple(id),
                };
                self.step(StepKind::Set(into.clone(), value), expr.span);
            }
        }
    }

    fn simple(&mut self, id: ExprId) -> Value {
        let expr = &self.tree[id];
        match &expr.kind {
            ExprKind::Unary(op, of) => Value::Unary(*op, self.peeked(*of)),
            ExprKind::Compare(op, left, right) => self.compared(*op, (*left, *right)),
            ExprKind::Convert(of) => Value::Convert(self.peeked(*of)),
            ExprKind::Make(parts) => {
                Value::Make(self.in_order(parts.iter(), 0, |builder, part| builder.operand(*part)))
            }
            ExprKind::Into(of) => self.into(*of, &expr.of),
            ExprKind::Is(of, members) => Value::Is(self.tested(*of), members.clone()),
            ExprKind::IsClass(of, class) => Value::IsClass(self.tested(*of), *class),
            ExprKind::Lend(of) if matches!(expr.of, Type::To(_)) => self.pointed(*of),
            ExprKind::Lend(of) => Value::Widen(expr.of.clone(), self.lent_out(*of)),
            ExprKind::Copy(of) => Value::Use(Operand::Copy(self.place_or_temp(*of))),
            _ => Value::Use(self.operand(id)),
        }
    }

    fn pointed(&mut self, of: ExprId) -> Value {
        let of = match self.tree[of].kind {
            ExprKind::Into(inner) if self.tree[of].of.members().contains(&self.tree[inner].of) => inner,
            _ => of,
        };
        let from = self.tree[of].of.clone();
        let made = if from == Type::None {
            self.done(of);
            Operand::Constant(Literal::None)
        } else {
            self.lent_out(of)
        };
        Value::Widen(from, made)
    }

    fn tested(&mut self, id: ExprId) -> crate::Place {
        match self.tree[id].kind {
            ExprKind::Copy(of) => self.place_or_temp(of),
            _ => self.place_or_temp(id),
        }
    }

    fn compared(&mut self, op: Compare, (left, right): (ExprId, ExprId)) -> Value {
        match self.sides(left, right).as_slice() {
            [left, right] => Value::Compare(op, left.clone(), right.clone()),
            _ => Value::Use(Operand::Constant(Literal::None)),
        }
    }

    fn sides(&mut self, left: ExprId, right: ExprId) -> Vec<Operand> {
        self.in_order([left, right].into_iter(), 0, Self::peeked)
    }

    pub(crate) fn as_written(&self, id: ExprId) -> ExprId {
        match self.tree[id].kind {
            ExprKind::Member(of)
                if matches!(self.tree[id].of, Type::Union(_))
                    && matches!(self.tree[of].of, Type::Class(..)) =>
            {
                of
            }
            _ => id,
        }
    }

    fn into(&mut self, id: ExprId, wanted: &Type) -> Value {
        let id = self.as_written(id);
        let of = self.tree[id].of.clone();
        let made = self.operand(id);
        self.turned(&of, wanted, made)
    }

    pub(crate) fn turned(&self, of: &Type, wanted: &Type, made: Operand) -> Value {
        match (of, wanted) {
            (Type::Union(_), _) => Value::Widen(of.clone(), made),
            (_, Type::Union(_)) => Value::Wrap(of.clone(), made),
            (Type::Bare(class, _), _) => Value::Box(*class, made),
            (Type::Class(class, _), _) if !self.classes()[*class].is_open => Value::Box(*class, made),
            _ => Value::Use(made),
        }
    }

    fn decided(&mut self, (left, right): (ExprId, ExprId), known: bool, into: &Place) {
        let span = self.tree[left].span;
        self.forked(left, |builder, holds| {
            if holds == known {
                let known = Value::Use(Operand::Constant(Literal::Bool(known)));
                builder.step(StepKind::Set(into.clone(), known), span);
            } else {
                builder.within(span, |builder| builder.value_into(into, right));
            }
        });
    }

    fn binary(&mut self, op: Binary, (left, right): Sides, into: &Place, span: Span) {
        let fails = self.program.fails;
        match op {
            Binary::Add | Binary::Sub | Binary::Mul if self.kind(into) == Type::Int => {
                return self.checked(op, (left, right), into, span);
            }
            Binary::Div => self.not_zero(&right, Literal::Float(0.0), fails.float_by_zero, span),
            Binary::FloorDiv => {
                self.not_zero(&right, Literal::Int(0), fails.int_by_zero, span);
                self.fits_division(&left, &right, span);
            }
            Binary::Mod => self.not_zero(&right, Literal::Int(0), fails.modulo_by_zero, span),
            _ => {}
        }
        self.step(StepKind::Set(into.clone(), Value::Binary(op, left, right)), span);
    }

    fn unless(&mut self, value: Value, fails: FuncId, span: Span) {
        let failed = self.hidden(Type::Bool, span);
        self.set(failed, value, span);
        self.fail_if(failed, fails, span);
    }

    fn fail_if(&mut self, failed: LocalId, fails: FuncId, span: Span) {
        let (raises, goes) = (self.block(), self.block());
        self.end_into(End::Branch(Operand::Peek(Place::local(failed)), raises, goes), span, raises);
        self.fail(fails, span);
        self.enter(goes);
    }

    fn not_zero(&mut self, right: &Operand, zero: Literal, fails: FuncId, span: Span) {
        let may_be_zero = match right {
            Operand::Constant(value) => *value == zero,
            _ => true,
        };
        if may_be_zero {
            self.unless(Value::Compare(Compare::Eq, right.clone(), Operand::Constant(zero)), fails, span);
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
        let peek = |local| Operand::Peek(Place::local(local));
        let both = Value::Binary(Binary::BitAnd, peek(least), peek(minus));
        self.unless(both, self.program.fails.too_big, span);
    }

    fn checked(&mut self, op: Binary, (left, right): Sides, into: &Place, span: Span) {
        let failed = self.hidden(Type::Bool, span);
        let result = self.hidden(Type::Int, span);
        self.step(StepKind::Checked { op, left, right, into: result, failed }, span);
        self.fail_if(failed, self.program.fails.too_big, span);
        self.step(StepKind::Set(into.clone(), Value::Use(Operand::Peek(Place::local(result)))), span);
    }
}
