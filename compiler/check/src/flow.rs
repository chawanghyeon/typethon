use types::syntax::{ExprId, ExprKind, Exprs, Literal, Stmt, StmtKind};

pub(crate) fn each_stmt<'a>(body: &'a [Stmt], visit: &mut dyn FnMut(&'a Stmt)) {
    for stmt in body {
        visit(stmt);
        for block in blocks(stmt) {
            each_stmt(block, visit);
        }
    }
}

fn blocks(stmt: &Stmt) -> Vec<&[Stmt]> {
    match &stmt.kind {
        StmtKind::If { then, other, .. } => vec![then, other],
        StmtKind::For { inside, .. } | StmtKind::While(_, inside) => vec![&inside.body, &inside.other],
        _ => Vec::new(),
    }
}

fn parts(stmt: &Stmt) -> Vec<ExprId> {
    match &stmt.kind {
        StmtKind::Return(value) | StmtKind::Raise(value) => value.iter().copied().collect(),
        StmtKind::Assign(targets, value) => std::iter::once(*value).chain(targets.iter().copied()).collect(),
        StmtKind::Annotated { target, value, .. } => value.iter().copied().chain([*target]).collect(),
        StmtKind::Augmented(target, _, value) => vec![*target, *value],
        StmtKind::For { target, items, .. } => vec![*items, *target],
        StmtKind::While(test, _) | StmtKind::If { test, .. } | StmtKind::Expr(test) => vec![*test],
        StmtKind::Assert(test, message) => std::iter::once(*test).chain(*message).collect(),
        _ => Vec::new(),
    }
}

fn inner(exprs: &Exprs, id: ExprId) -> Vec<ExprId> {
    match &exprs[id].kind {
        ExprKind::Binary(_, a, b) | ExprKind::Subscript(a, b) => vec![*a, *b],
        ExprKind::Unary(_, a) | ExprKind::Attribute(a, _) => vec![*a],
        ExprKind::And(all) | ExprKind::Or(all) => all.clone(),
        ExprKind::Compare(a, rest) => std::iter::once(*a).chain(rest.iter().map(|(_, b)| *b)).collect(),
        ExprKind::Choice { test, then, other } => vec![*then, *test, *other],
        ExprKind::Call(call) => {
            let given = call.args.iter().copied().chain(call.keywords.iter().map(|k| k.value));
            std::iter::once(call.callee).chain(given).collect()
        }
        _ => Vec::new(),
    }
}

fn walk(exprs: &Exprs, id: ExprId, visit: &mut dyn FnMut(ExprId)) {
    for part in inner(exprs, id) {
        walk(exprs, part, visit);
    }
    visit(id);
}

pub(crate) fn each_expr(exprs: &Exprs, body: &[Stmt], visit: &mut dyn FnMut(ExprId)) {
    each_stmt(body, &mut |stmt| parts(stmt).into_iter().for_each(|id| walk(exprs, id, visit)));
}

fn leaves_loop(body: &[Stmt]) -> bool {
    body.iter().any(|stmt| match &stmt.kind {
        StmtKind::Break => true,
        StmtKind::If { then, other, .. } => leaves_loop(then) || leaves_loop(other),
        StmtKind::For { inside, .. } | StmtKind::While(_, inside) => leaves_loop(&inside.other),
        _ => false,
    })
}

pub(crate) fn passes_end(exprs: &Exprs, body: &[Stmt]) -> bool {
    body.iter().all(|stmt| match &stmt.kind {
        StmtKind::Return(_) | StmtKind::Raise(_) | StmtKind::Break | StmtKind::Continue => false,
        StmtKind::If { then, other, .. } => passes_end(exprs, then) || passes_end(exprs, other),
        StmtKind::While(test, inside) => {
            let forever = matches!(exprs[*test].kind, ExprKind::Literal(Literal::Bool(true)));
            leaves_loop(&inside.body) || (!forever && passes_end(exprs, &inside.other))
        }
        StmtKind::For { inside, .. } => leaves_loop(&inside.body) || passes_end(exprs, &inside.other),
        _ => true,
    })
}
