use std::collections::BTreeSet;

use types::syntax::{ExprId, ExprKind, Exprs, Name, Stmt, StmtKind};

pub enum Load<'a> {
    Value(usize),
    Run(&'a Stmt, Vec<usize>),
}

fn names_in(exprs: &Exprs, target: ExprId, found: &mut Vec<(Name, ExprId)>) {
    match &exprs[target].kind {
        ExprKind::Name(name) => found.push((name.clone(), target)),
        ExprKind::Tuple(all) | ExprKind::List(all) => all.iter().for_each(|one| names_in(exprs, *one, found)),
        ExprKind::Star(one) => names_in(exprs, *one, found),
        _ => {}
    }
}

pub(crate) fn names_bound(exprs: &Exprs, stmt: &Stmt, found: &mut Vec<(Name, ExprId)>) {
    match &stmt.kind {
        StmtKind::Assign(targets, _) => targets.iter().for_each(|one| names_in(exprs, *one, found)),
        StmtKind::Annotated { target, .. }
        | StmtKind::Augmented(target, ..)
        | StmtKind::For { target, .. } => names_in(exprs, *target, found),
        StmtKind::With { items, .. } => {
            items.iter().filter_map(|(_, name)| *name).for_each(|one| names_in(exprs, one, found));
        }
        _ => {}
    }
    for block in stmt.blocks() {
        block.iter().for_each(|one| names_bound(exprs, one, found));
    }
}

pub(crate) fn names_changed(exprs: &Exprs, stmt: &Stmt) -> BTreeSet<Name> {
    let mut found = Vec::new();
    names_bound(exprs, stmt, &mut found);
    found.into_iter().map(|(name, _)| name).collect()
}

fn is_whole(stmt: &Stmt) -> bool {
    let is_held = match &stmt.kind {
        StmtKind::Function(_)
        | StmtKind::Class(_)
        | StmtKind::Import(_)
        | StmtKind::Alias { .. }
        | StmtKind::Return(_)
        | StmtKind::Global(_)
        | StmtKind::Nonlocal(_)
        | StmtKind::Other(_) => false,
        StmtKind::For { is_async, .. } | StmtKind::With { is_async, .. } => !is_async,
        _ => true,
    };
    is_held && stmt.blocks().into_iter().flatten().all(is_whole)
}

pub(crate) fn is_run(stmt: &Stmt) -> bool {
    !matches!(
        stmt.kind,
        StmtKind::Annotated { value: None, .. } | StmtKind::Pass | StmtKind::Break | StmtKind::Continue
    ) && is_whole(stmt)
}

pub(crate) fn is_read_outside(exprs: &Exprs, name: &Name, stmt: &Stmt) -> bool {
    let is_inside = |one: &types::syntax::Expr| {
        one.span.file == stmt.span.file && stmt.span.start <= one.span.start && one.span.end <= stmt.span.end
    };
    exprs.iter().any(|one| one.name() == Some(name) && !is_inside(one))
}
