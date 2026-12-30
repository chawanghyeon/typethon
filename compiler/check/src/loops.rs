use types::syntax::diagnostics::{Code, large};
use types::syntax::{self as ast, ExprKind as AstKind, Literal};
use types::{ExprId, ExprKind, Limit, LocalId, Range, StmtKind, Type};

use crate::stmts::FnCx;
use crate::{Checked, Failed};

impl FnCx<'_, '_> {
    pub(crate) fn range(
        &mut self,
        target: ast::ExprId,
        items: ast::ExprId,
    ) -> Checked<(Vec<StmtKind>, Range)> {
        let exprs = self.exprs;
        let span = exprs[items].span;
        let args = match &exprs[items].kind {
            AstKind::Call(call) if self.is_builtin(call.callee, "range") && call.keywords.is_empty() => {
                &call.args
            }
            _ => {
                let made = self.expr(items)?;
                let text = format!("cannot loop over {}", self.tree[made].of);
                return self.fail(Code::InvalidLoop, span, text);
            }
        };
        let given = self.numbers("range", args)?;
        let one = self.literal(&Literal::Int(1), span)?;
        let zero = self.literal(&Literal::Int(0), span)?;
        let (start, stop, step) = match given.as_slice() {
            [stop] => (zero, *stop, one),
            [start, stop] => (*start, *stop, one),
            [start, stop, step] => (*start, *stop, *step),
            _ => {
                let text = format!("`range` takes 1 or 2 or 3 argument(s), got {}", given.len());
                return self.fail(Code::InvalidArguments, span, text);
            }
        };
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
        let count = self.library("range_length", read.clone(), span)?;
        let ends: [ExprId; 3] = read.try_into().map_err(|_| Failed)?;
        let range = Range { target, start: ends[0], step: ends[2], limit: Limit::Count(count) };
        Ok((before, range))
    }

    pub(crate) fn counts_in_module(&mut self, target: ast::ExprId, from: LocalId) -> Option<StmtKind> {
        let span = self.exprs[target].span;
        let AstKind::Name(name) = &self.exprs[target].kind else {
            return None;
        };
        let (at, kind) = self.module_value(name).filter(|_| self.globals.contains(name))?;
        let read = self.add(ExprKind::Local(from), kind, span);
        Some(StmtKind::SetGlobal(at, read))
    }

    fn counter(&mut self, target: ast::ExprId) -> Checked<LocalId> {
        let name = self.name_of(target)?;
        if self.globals.contains(name) {
            let (_, kind) = self.module_value(name).ok_or(Failed)?;
            if kind == Type::Int {
                return Ok(self.hidden(kind, self.exprs[target].span));
            }
            let text = format!("cannot assign int to `{name}` of type {kind}");
            return self.fail(Code::InvalidAssignment, self.exprs[target].span, text);
        }
        let Some(local) = self.names.get(name).copied() else {
            return Ok(self.bind(name, Type::Int, target));
        };
        let kind = self.locals[large(local.0)].kind.clone();
        if kind == Type::Int {
            return Ok(local);
        }
        let text = format!("cannot assign int to `{name}` of type {kind}");
        self.fail(Code::InvalidAssignment, self.exprs[target].span, text)
    }
}
