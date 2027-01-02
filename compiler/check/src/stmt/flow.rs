use std::collections::BTreeSet;
use types::syntax::diagnostics::Span;
use types::syntax::{ExprId, ExprKind, Exprs, Function, Literal, Name, Stmt, StmtKind, Unary};

use declare::read::flow::{each_expr, each_stmt, targets, walk};

fn ends_turns(body: &[Stmt]) -> bool {
    let mut again = false;
    each_stmt(body, &mut |stmt| again |= matches!(stmt.kind, StmtKind::Continue));
    let leaves =
        |stmt: &Stmt| matches!(stmt.kind, StmtKind::Break | StmtKind::Return(_) | StmtKind::Raise(..));
    !again && body.iter().any(leaves)
}

pub(super) fn given_again(exprs: &Exprs, body: &[Stmt], name: &Name) -> Option<Span> {
    if ends_turns(body) {
        return None;
    }
    body.iter().find_map(|stmt| {
        let mut found = Vec::new();
        match &stmt.kind {
            StmtKind::Assign(all, _) => all.iter().for_each(|one| targets(exprs, *one, &mut found)),
            StmtKind::Annotated { target, .. } | StmtKind::For { target, .. } => {
                targets(exprs, *target, &mut found);
            }
            _ => {}
        }
        let own = found.into_iter().find(|id| name_of(exprs, *id) == Some(name)).map(|id| exprs[id].span);
        own.or_else(|| stmt.blocks().into_iter().find_map(|block| given_again(exprs, block, name)))
    })
}

fn name_of(exprs: &Exprs, id: ExprId) -> Option<&Name> {
    match &exprs[id].kind {
        ExprKind::Name(name) => Some(name),
        _ => None,
    }
}

fn is_nested(stmt: &Stmt) -> bool {
    matches!(stmt.kind, StmtKind::Function(_) | StmtKind::Global(_))
}

pub(crate) fn only_called(exprs: &Exprs, body: &[Stmt], name: &Name) -> bool {
    let (mut is_plain, mut others) = (true, 0);
    each_stmt(body, &mut |stmt| {
        is_plain &= !is_nested(stmt)
            && !matches!(stmt.kind, StmtKind::Match(..) | StmtKind::Try(_) | StmtKind::With { .. });
    });
    each_expr(exprs, body, &mut |id| match &exprs[id].kind {
        ExprKind::Name(known) if known == name => others += 1,
        ExprKind::Call(call) if name_of(exprs, call.callee) == Some(name) => others -= 1,
        ExprKind::Lambda(..) => is_plain = false,
        _ => {}
    });
    is_plain && others == 1
}

fn named_inside(exprs: &Exprs, func: &Function, found: &mut BTreeSet<Name>) {
    for usual in func.params.iter().filter_map(|param| param.default) {
        walk(exprs, usual, &mut |id| named_at(exprs, id, found));
    }
    each_expr(exprs, &func.body, &mut |id| named_at(exprs, id, found));
    each_stmt(&func.body, &mut |stmt| {
        if let StmtKind::Function(inner) = &stmt.kind {
            named_inside(exprs, inner, found);
        }
    });
}

fn named_at(exprs: &Exprs, id: ExprId, found: &mut BTreeSet<Name>) {
    match &exprs[id].kind {
        ExprKind::Name(name) => found.extend([name.clone()]),
        ExprKind::Lambda(func) => named_inside(exprs, func, found),
        _ => {}
    }
}

pub(crate) fn unread(exprs: &Exprs, body: &[Stmt]) -> BTreeSet<Name> {
    let (mut set, mut read) = (Vec::new(), BTreeSet::new());
    each_stmt(body, &mut |stmt| match &stmt.kind {
        StmtKind::Assign(all, _) => {
            all.iter().for_each(|one| targets(exprs, *one, &mut set));
            let names = all.iter().filter_map(|one| name_of(exprs, *one));
            read.extend(names.cloned());
        }
        StmtKind::For { target, .. } => targets(exprs, *target, &mut set),
        StmtKind::Function(func) => named_inside(exprs, func, &mut read),
        StmtKind::Global(names) => read.extend(names.iter().cloned()),
        _ => {}
    });
    each_expr(exprs, body, &mut |id| {
        if let ExprKind::Many { over, .. } = &exprs[id].kind {
            over.iter().for_each(|one| targets(exprs, one.target, &mut set));
        }
    });
    each_expr(exprs, body, &mut |id| {
        if !set.contains(&id) {
            named_at(exprs, id, &mut read);
        }
    });
    let names = set.iter().filter_map(|id| name_of(exprs, *id));
    names.filter(|name| !read.contains(*name)).cloned().collect()
}

pub(super) fn never_empty(exprs: &Exprs, items: ExprId) -> bool {
    match &exprs[items].kind {
        ExprKind::Tuple(all) | ExprKind::List(all) | ExprKind::Set(all) => {
            all.iter().any(|id| !matches!(exprs[*id].kind, ExprKind::Star(_)))
        }
        ExprKind::Literal(Literal::Str(text)) => !text.is_empty(),
        ExprKind::Call(call) if matches!(&exprs[call.callee].kind, ExprKind::Name(name) if &**name == "range") =>
        {
            let ends: Option<Vec<i64>> = call.args.iter().map(|arg| number(exprs, *arg)).collect();
            match ends.as_deref() {
                Some([stop]) => *stop > 0,
                Some([start, stop]) => start < stop,
                Some([start, stop, step]) => *step > 0 && start < stop || *step < 0 && start > stop,
                _ => false,
            }
        }
        _ => false,
    }
}

fn number(exprs: &Exprs, id: ExprId) -> Option<i64> {
    match &exprs[id].kind {
        ExprKind::Literal(Literal::Int(n)) => Some(*n),
        ExprKind::Unary(Unary::Neg, of) => number(exprs, *of).and_then(i64::checked_neg),
        _ => None,
    }
}
