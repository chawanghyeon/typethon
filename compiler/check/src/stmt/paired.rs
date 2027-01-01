use types::syntax::diagnostics::Span;
use types::syntax::{self as ast, ExprKind, Stmt};

use declare::read::flow::{each_stmt, inner};

const LOOPS: [&str; 7] = ["iter", "map", "filter", "zip", "enumerate", "reversed", "range"];

const VIEWS: [&str; 3] = ["items", "keys", "values"];

pub(super) fn waits_for_first(exprs: &ast::Exprs, id: ast::ExprId) -> bool {
    match &exprs[id].kind {
        ExprKind::Many { over, .. } => over.first().is_some_and(|one| is_plain(exprs, one.items)),
        ExprKind::Call(call) => is_loop(exprs, call) && is_plain(exprs, id),
        _ => false,
    }
}

fn is_loop(exprs: &ast::Exprs, call: &ast::Call) -> bool {
    exprs[call.callee].name().is_some_and(|name| LOOPS.contains(&&**name))
}

fn is_plain(exprs: &ast::Exprs, id: ast::ExprId) -> bool {
    match &exprs[id].kind {
        ExprKind::Call(call) => {
            let is_view =
                matches!(&exprs[call.callee].kind, ExprKind::Attribute(_, name) if VIEWS.contains(&&**name));
            (is_view || is_loop(exprs, call)) && inner(exprs, id).into_iter().all(|one| is_plain(exprs, one))
        }
        ExprKind::Attribute(of, _) => is_plain(exprs, *of),
        ExprKind::Subscript(of, at) => is_plain(exprs, *of) && is_plain(exprs, *at),
        ExprKind::Name(_) | ExprKind::Literal(_) | ExprKind::Lambda(_) => true,
        _ => false,
    }
}

pub(super) fn only_returned(body: &[Stmt]) -> Option<(ast::ExprId, Span)> {
    let (last, before) = body.split_last()?;
    let ast::StmtKind::Return(Some(value)) = last.kind else { return None };
    let mut count = 0;
    each_stmt(before, &mut |stmt| count += usize::from(matches!(stmt.kind, ast::StmtKind::Return(_))));
    (count == 0).then_some((value, last.span))
}
