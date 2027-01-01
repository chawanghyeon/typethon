use types::syntax::{ExprId, ExprKind, Exprs, Piece, Stmt, StmtKind};

pub fn each_stmt<'a>(body: &'a [Stmt], visit: &mut dyn FnMut(&'a Stmt)) {
    for stmt in body {
        visit(stmt);
        for block in stmt.blocks() {
            each_stmt(block, visit);
        }
    }
}

pub fn parts(stmt: &Stmt) -> Vec<ExprId> {
    match &stmt.kind {
        StmtKind::Return(value) => value.iter().copied().collect(),
        StmtKind::Raise(value, cause) => value.iter().chain(cause).copied().collect(),
        StmtKind::Assign(targets, value) => std::iter::once(*value).chain(targets.iter().copied()).collect(),
        StmtKind::Annotated { target, value, .. } => value.iter().copied().chain([*target]).collect(),
        StmtKind::Augmented(target, _, value) => vec![*target, *value],
        StmtKind::For { target, items, .. } => vec![*items, *target],
        StmtKind::While(test, _) | StmtKind::If { test, .. } | StmtKind::Expr(test) => vec![*test],
        StmtKind::Match(subject, _) => vec![*subject],
        StmtKind::Assert(test, message) => std::iter::once(*test).chain(*message).collect(),
        StmtKind::Delete(targets) => targets.clone(),
        StmtKind::With { items, .. } => {
            items.iter().flat_map(|(of, into)| [*of].into_iter().chain(*into)).collect()
        }
        _ => Vec::new(),
    }
}

fn pieces(all: &[Piece], found: &mut Vec<ExprId>) {
    for piece in all {
        if let Piece::Value { value, spec, .. } = piece {
            found.push(*value);
            pieces(spec, found);
        }
    }
}

pub fn inner(exprs: &Exprs, id: ExprId) -> Vec<ExprId> {
    match &exprs[id].kind {
        ExprKind::Binary(_, a, b) | ExprKind::Subscript(a, b) | ExprKind::Named(a, b) => vec![*a, *b],
        ExprKind::Unary(_, a) | ExprKind::Attribute(a, _) | ExprKind::Star(a) => vec![*a],
        ExprKind::And(all) | ExprKind::Or(all) => all.clone(),
        ExprKind::Compare(a, rest) => std::iter::once(*a).chain(rest.iter().map(|(_, b)| *b)).collect(),
        ExprKind::Choice { test, then, other } => vec![*then, *test, *other],
        ExprKind::Call(call) => {
            let given = call.args.iter().copied().chain(call.keywords.iter().map(|k| k.value));
            std::iter::once(call.callee).chain(given).collect()
        }
        _ => displayed(exprs, id),
    }
}

fn displayed(exprs: &Exprs, id: ExprId) -> Vec<ExprId> {
    match &exprs[id].kind {
        ExprKind::List(all) | ExprKind::Tuple(all) | ExprKind::Set(all) => all.clone(),
        ExprKind::Dict(all) => {
            all.iter().flat_map(|(key, value)| key.iter().copied().chain([*value])).collect()
        }
        ExprKind::Slice(ends) => ends.iter().flatten().copied().collect(),
        ExprKind::Text(all) => {
            let mut found = Vec::new();
            pieces(all, &mut found);
            found
        }
        ExprKind::Many { made, value, over, .. } => {
            let loops =
                over.iter().flat_map(|one| [one.items, one.target].into_iter().chain(one.tests.clone()));
            loops.chain([*made]).chain(*value).collect()
        }
        ExprKind::Await(of) | ExprKind::YieldFrom(of) => vec![*of],
        ExprKind::Yield(of) => of.iter().copied().collect(),
        _ => Vec::new(),
    }
}

pub fn walk(exprs: &Exprs, id: ExprId, visit: &mut dyn FnMut(ExprId)) {
    for part in inner(exprs, id) {
        walk(exprs, part, visit);
    }
    visit(id);
}

pub fn each_expr(exprs: &Exprs, body: &[Stmt], visit: &mut dyn FnMut(ExprId)) {
    each_stmt(body, &mut |stmt| parts(stmt).into_iter().for_each(|id| walk(exprs, id, visit)));
}

pub fn targets(exprs: &Exprs, id: ExprId, found: &mut Vec<ExprId>) {
    match &exprs[id].kind {
        ExprKind::Tuple(all) | ExprKind::List(all) => all.iter().for_each(|one| targets(exprs, *one, found)),
        ExprKind::Star(of) => targets(exprs, *of, found),
        ExprKind::Name(_) => found.push(id),
        _ => {}
    }
}
