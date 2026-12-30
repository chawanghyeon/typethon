use types::syntax::diagnostics::{Code, Fix, Span, large};
use types::syntax::{self as ast, Compare, ExprKind as Ast, Literal, Name, Unary};
use types::{ExprId, ExprKind, Type};

use crate::stmts::FnCx;
use crate::{Checked, Failed};

impl FnCx<'_, '_> {
    pub(crate) fn expr(&mut self, id: ast::ExprId) -> Checked<ExprId> {
        let exprs = self.exprs;
        let expr = &exprs[id];
        let span = expr.span;
        match &expr.kind {
            Ast::Literal(value) => self.literal(value, span),
            Ast::Name(name) => self.name(name, span),
            Ast::Binary(op, left, right) => {
                let (left, right) = (self.expr(*left)?, self.expr(*right)?);
                self.combined(*op, left, right, span)
            }
            Ast::Unary(op, of) => self.unary(*op, *of, span),
            Ast::And(values) | Ast::Or(values) => self.either(values, matches!(expr.kind, Ast::And(_)), span),
            Ast::Compare(first, rest) => {
                let first = self.expr(*first)?;
                self.chain(first, rest, span)
            }
            Ast::Choice { test, then, other } => self.choice(*test, (*then, *other), span),
            Ast::Call(call) => self.call(call, span),
            Ast::Attribute(..) | Ast::Subscript(..) | Ast::Ellipsis => {
                self.unsupported("this expression", span)
            }
            Ast::Other(what) => self.unsupported(what, span),
        }
    }

    pub(crate) fn all(
        &mut self,
        ids: &[ast::ExprId],
        each: fn(&mut Self, ast::ExprId) -> Checked<ExprId>,
    ) -> Checked<Vec<ExprId>> {
        let made: Vec<Checked<ExprId>> = ids.iter().map(|id| each(self, *id)).collect();
        made.into_iter().collect()
    }

    pub(crate) fn literal(&mut self, value: &Literal, span: Span) -> Checked<ExprId> {
        if *value == Literal::HugeInt {
            return self.fail(Code::IntegerOverflow, span, "this int does not fit in 64 bits");
        }
        let of = crate::signatures::literal_type(value);
        Ok(self.add(ExprKind::Literal(value.clone()), of, span))
    }

    fn name(&mut self, name: &Name, span: Span) -> Checked<ExprId> {
        if let Some(local) = self.names.get(name).copied() {
            let kind = self.locals[large(local.0)].kind.clone();
            return if kind.is_unknown() {
                Err(Failed)
            } else {
                Ok(self.add(ExprKind::Local(local), kind, span))
            };
        }
        if self.stored.contains(name) && !self.globals.contains(name) {
            return self.fail(Code::UnboundVariable, span, format!("`{name}` is used before it is assigned"));
        }
        if let Some((at, kind)) = self.module_value(name) {
            let constant = &self.world.units[self.unit].found.constants[at];
            if constant.changes {
                return Ok(self.add(ExprKind::Global(at), kind, span));
            }
            let value = constant.value.clone();
            return self.literal(&value, span);
        }
        if self.world.units[self.unit].found.is_failed(name) {
            return Err(Failed);
        }
        if self.world.named(self.unit, name).is_some() {
            return self.unsupported("a function used as a value", span);
        }
        self.fail(Code::UnresolvedReference, span, format!("`{name}` is not defined"))
    }

    pub(crate) fn kept(&mut self, value: ExprId) -> (types::LocalId, ExprId) {
        let (of, span) = (self.tree[value].of.clone(), self.tree[value].span);
        let local = self.hidden(of.clone(), span);
        (local, self.add(ExprKind::Local(local), of, span))
    }

    fn unary(&mut self, op: Unary, of: ast::ExprId, span: Span) -> Checked<ExprId> {
        if op == Unary::Not {
            let test = self.condition(of)?;
            return Ok(self.add(ExprKind::Unary(Unary::Not, test), Type::Bool, span));
        }
        let made = self.expr(of)?;
        let kind = self.tree[made].of.clone();
        match (op, &kind) {
            (Unary::Pos, Type::Int | Type::Float) => Ok(made),
            (Unary::Neg, Type::Int | Type::Float) | (Unary::Invert, Type::Int) => {
                Ok(self.add(ExprKind::Unary(op, made), kind, span))
            }
            _ => self.fail(Code::UnsupportedOperator, span, format!("unsupported operand type {kind}")),
        }
    }

    pub(crate) fn condition(&mut self, id: ast::ExprId) -> Checked<ExprId> {
        let exprs = self.exprs;
        let span = exprs[id].span;
        match &exprs[id].kind {
            Ast::And(values) => self.tests(values, ExprKind::And, span),
            Ast::Or(values) => self.tests(values, ExprKind::Or, span),
            _ => {
                let made = self.expr(id)?;
                self.truth(made)
            }
        }
    }

    fn tests(
        &mut self,
        values: &[ast::ExprId],
        join: fn(ExprId, ExprId) -> ExprKind,
        span: Span,
    ) -> Checked<ExprId> {
        let mut rest = self.all(values, Self::condition)?.into_iter().rev();
        let last = rest.next().ok_or(Failed)?;
        Ok(rest.fold(last, |joined, one| self.add(join(one, joined), Type::Bool, span)))
    }

    pub(crate) fn truth(&mut self, made: ExprId) -> Checked<ExprId> {
        let (of, span) = (self.tree[made].of.clone(), self.tree[made].span);
        let zero = match of {
            Type::Bool => return Ok(made),
            Type::Int => Literal::Int(0),
            Type::Float => Literal::Float(0.0),
            Type::Str => return self.unsupported("the truth of a str", span),
            Type::None | Type::Unknown => {
                return self.fail(
                    Code::ImplicitTruthiness,
                    span,
                    "this value is always None, so the test has one answer",
                );
            }
        };
        let zero = self.literal(&zero, span)?;
        Ok(self.add(ExprKind::Compare(Compare::NotEq, made, zero), Type::Bool, span))
    }

    fn either(&mut self, values: &[ast::ExprId], and: bool, span: Span) -> Checked<ExprId> {
        let mut rest = self.all(values, Self::expr)?.into_iter().rev();
        let last = rest.next().ok_or(Failed)?;
        let of = self.tree[last].of.clone();
        let mut joined = last;
        for value in rest {
            let got = self.tree[value].of.clone();
            if got != of {
                return self.two_types(&got, &of, span);
            }
            let (local, read) = self.kept(value);
            let test = self.truth(read)?;
            let (then, other) = if and { (joined, read) } else { (read, joined) };
            let choice = self.add(ExprKind::Choice(test, then, other), of.clone(), span);
            joined = self.add(ExprKind::Set(local, value, choice), of.clone(), span);
        }
        Ok(joined)
    }

    fn two_types(&mut self, one: &Type, other: &Type, span: Span) -> Checked<ExprId> {
        let text = format!("this value may be {one} or {other}, and typethon does not have unions yet");
        self.fail_with(Code::UnsupportedOperator, span, text, Fix::help("give both sides one type"))
    }

    fn choice(
        &mut self,
        test: ast::ExprId,
        sides: (ast::ExprId, ast::ExprId),
        span: Span,
    ) -> Checked<ExprId> {
        let test = self.condition(test);
        let (then, other) = (self.expr(sides.0), self.expr(sides.1));
        let (test, then, other) = (test?, then?, other?);
        let (one, two) = (self.tree[then].of.clone(), self.tree[other].of.clone());
        if one != two {
            return self.two_types(&one, &two, span);
        }
        Ok(self.add(ExprKind::Choice(test, then, other), one, span))
    }

    fn chain(&mut self, first: ExprId, rest: &[(Compare, ast::ExprId)], span: Span) -> Checked<ExprId> {
        let Some(((op, right), more)) = rest.split_first() else {
            return Err(Failed);
        };
        let right = self.expr(*right)?;
        if more.is_empty() {
            return self.compared(*op, first, right, span);
        }
        let (left_kept, left) = self.kept(first);
        let (right_kept, middle) = self.kept(right);
        let here = self.compared(*op, left, middle, span)?;
        let after = self.chain(middle, more, span)?;
        let both = self.add(ExprKind::And(here, after), Type::Bool, span);
        let inner = self.add(ExprKind::Set(right_kept, right, both), Type::Bool, span);
        Ok(self.add(ExprKind::Set(left_kept, first, inner), Type::Bool, span))
    }
}
