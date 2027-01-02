use types::syntax::diagnostics::{Code, Span, large};
use types::syntax::{self as ast, ExprKind as AstKind, Literal};
use types::{ExprId, ExprKind, Limit, LocalId, Range, StmtKind, Type};

use crate::context::FnCx;
use crate::stmt::sources::{Gives, wrapped_until};
use crate::{Checked, Failed};
use declare::name::names::functions;

impl<'a> FnCx<'_, 'a> {
    pub(super) fn is_deep(&self, items: ast::ExprId) -> bool {
        matches!(&self.exprs[items].kind,
            AstKind::Many { how: ast::Many::Each, over, .. } if over.len() > 1)
    }

    pub(super) fn left_loops(&self) -> Vec<StmtKind> {
        let mut out: Vec<StmtKind> =
            self.leaves.iter().map(|(local, yes)| StmtKind::Set(*local, *yes)).collect();
        out.push(StmtKind::Break);
        out
    }

    pub(super) fn for_deep(
        &mut self,
        stmt: &'a ast::Stmt,
        (target, items): (ast::ExprId, ast::ExprId),
        inside: &'a ast::Loop,
    ) -> Checked<Vec<StmtKind>> {
        let span = stmt.span;
        let step = self.steps_over(items, span);
        let taken = step.and_then(|step| {
            let gives = Gives::One(step.only()?);
            Ok((self.take(target, gives, items)?, step.around))
        });
        if taken.is_err() {
            self.lose(stmt);
        }
        let mut turn = self.enters(span, Some(target));
        let ((left, is_left), no, yes) = self.flag(span);
        turn.leaves = Some((left, yes));
        let (body, other) = self.looped(inside, turn);
        let (mut inner, around) = taken?;
        inner.push(StmtKind::If(yes, body, Vec::new()));
        let mut out = vec![StmtKind::Set(left, no)];
        out.extend(wrapped_until(around, inner, Some(is_left), span));
        if let Some(StmtKind::While(_, _, last)) =
            out.iter_mut().rev().find(|kind| matches!(kind, StmtKind::While(..)))
        {
            last.extend(other);
        }
        Ok(out)
    }

    pub(crate) fn range(
        &mut self,
        target: ast::ExprId,
        items: ast::ExprId,
    ) -> Checked<(Vec<StmtKind>, Range)> {
        let exprs = self.exprs;
        let span = exprs[items].span;
        let AstKind::Call(ast::Call { args, .. }) = &exprs[items].kind else {
            return Err(Failed);
        };
        let [start, stop, step] = self.range_ends(args, span)?;
        let target = self.counter(target)?;
        if let ExprKind::Literal(Literal::Int(by @ (1 | -1))) = self.tree[step].kind {
            let limit = Limit::Stop { at: stop, up: by == 1 };
            return Ok((Vec::new(), Range { target, start, step, limit }));
        }
        let mut before = Vec::new();
        let mut read = Vec::new();
        for value in [start, stop, step] {
            let (local, again) = self.kept(value);
            before.push(StmtKind::Set(local, value));
            read.push(again);
        }
        let count = self.library(functions::RANGE_LENGTH, read.clone(), span)?;
        let ends: [ExprId; 3] = read.try_into().map_err(|_| Failed)?;
        let range = Range { target, start: ends[0], step: ends[2], limit: Limit::Count(count) };
        Ok((before, range))
    }

    pub(crate) fn range_ends(&mut self, args: &[ast::ExprId], span: Span) -> Checked<[ExprId; 3]> {
        let given = self.numbers("range", args)?;
        let (zero, one) = (self.literal_int(0, span), self.literal_int(1, span));
        match given.as_slice() {
            [stop] => Ok([zero, *stop, one]),
            [start, stop] => Ok([*start, *stop, one]),
            [start, stop, step] => Ok([*start, *stop, *step]),
            _ => {
                let text = format!("`range` takes 1 or 2 or 3 argument(s), got {}", given.len());
                self.fail(Code::InvalidArguments, span, text)
            }
        }
    }

    pub(crate) fn is_counted(&self, target: ast::ExprId, items: ast::ExprId) -> bool {
        matches!(&self.exprs[target].kind, AstKind::Name(_))
            && matches!(&self.exprs[items].kind, AstKind::Call(call)
                if self.is_builtin(call.callee, "range") && call.keywords.is_empty())
    }

    pub(super) fn counts_in_module(&mut self, target: ast::ExprId, from: LocalId) -> Option<StmtKind> {
        let span = self.exprs[target].span;
        let AstKind::Name(name) = &self.exprs[target].kind else {
            return None;
        };
        let at = self.module_value(name).filter(|_| self.globals.contains(name))?;
        let read = self.add(ExprKind::Local(from), Type::Int, span);
        let place = self.add(ExprKind::Global(at), Type::Int, span);
        Some(StmtKind::Store(place, read))
    }

    fn counter(&mut self, target: ast::ExprId) -> Checked<LocalId> {
        let name = self.name_of(target)?;
        let known = match self.names.get(name) {
            _ if self.globals.contains(name) => {
                let at = self.module_value(name).ok_or(Failed)?;
                (self.hidden(Type::Int, self.exprs[target].span), self.world.values[at].kind.clone())
            }
            Some(local) if self.unread.contains(name) && self.locals[large(local.0)].kind != Type::Int => {
                return Ok(self.bind(name, Type::Int, target));
            }
            Some(local) => (*local, Some(self.locals[large(local.0)].kind.clone())),
            None => return Ok(self.bind(name, Type::Int, target)),
        };
        match known {
            (local, Some(Type::Int)) => Ok(local),
            (_, kind) => {
                let text = format!("cannot assign int to `{name}` of type {}", kind.unwrap_or(Type::Unknown));
                self.fail(Code::InvalidAssignment, self.exprs[target].span, text)
            }
        }
    }
}
