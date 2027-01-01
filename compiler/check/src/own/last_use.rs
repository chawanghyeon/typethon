use types::syntax::diagnostics::{Span, large};
use types::syntax::{self as ast, Name, Stmt, StmtKind};
use types::{ExprId, ExprKind, Hold};

use crate::context::FnCx;
use declare::read::flow::{each_expr, each_stmt};

fn holds(stmt: &Stmt, at: Span) -> bool {
    stmt.span.start <= at.start && at.end <= stmt.span.end
}

impl FnCx<'_, '_> {
    pub(super) fn ends_here(&self, made: ExprId) -> bool {
        let ExprKind::Local(local) = self.tree[made].kind else {
            return false;
        };
        let (at, span) = (large(local.0), self.tree[made].span);
        let known = &self.locals[at];
        known.hold == Hold::Own
            && at >= self.modes.len()
            && self.names.get(&known.name) == Some(&local)
            && !self
                .nested
                .iter()
                .any(|one| crate::call::nested::free_names(self.exprs, one.decl).contains(&known.name))
            && !self.is_named_after(&known.name, span.end)
            && self.is_given_each_turn(&known.name, span)
    }

    fn is_given_each_turn(&self, name: &Name, at: Span) -> bool {
        let mut inner: Option<&[Stmt]> = None;
        each_stmt(self.body, &mut |stmt| {
            if let StmtKind::For { inside, .. } | StmtKind::While(_, inside) = &stmt.kind
                && holds(stmt, at)
            {
                inner = Some(&inside.body);
            }
        });
        let Some(body) = inner else { return true };
        let is_it = |id: ast::ExprId| self.exprs[id].name() == Some(name);
        let gives = |stmt: &Stmt| match &stmt.kind {
            StmtKind::Assign(all, _) => all.iter().copied().find(|id| is_it(*id)).map(|id| (id, stmt.span)),
            _ => None,
        };
        let Some((target, first)) = body.iter().find_map(gives) else { return false };
        let mut is_read = false;
        each_expr(self.exprs, body, &mut |id| {
            is_read |= id != target && is_it(id) && self.exprs[id].span.start < first.end;
        });
        !is_read && first.end <= at.start
    }
}
