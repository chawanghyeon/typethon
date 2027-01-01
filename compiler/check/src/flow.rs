use std::collections::BTreeSet;

use types::syntax::diagnostics::Span;
use types::syntax::{ExprId, ExprKind, Exprs, Literal, Name, Piece, Stmt, StmtKind, Unary};

pub(crate) fn each_stmt<'a>(body: &'a [Stmt], visit: &mut dyn FnMut(&'a Stmt)) {
    for stmt in body {
        visit(stmt);
        for block in stmt.blocks() {
            each_stmt(block, visit);
        }
    }
}

pub(crate) fn parts(stmt: &Stmt) -> Vec<ExprId> {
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

pub(crate) fn inner(exprs: &Exprs, id: ExprId) -> Vec<ExprId> {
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

pub(crate) fn walk(exprs: &Exprs, id: ExprId, visit: &mut dyn FnMut(ExprId)) {
    for part in inner(exprs, id) {
        walk(exprs, part, visit);
    }
    visit(id);
}

pub(crate) fn each_expr(exprs: &Exprs, body: &[Stmt], visit: &mut dyn FnMut(ExprId)) {
    each_stmt(body, &mut |stmt| parts(stmt).into_iter().for_each(|id| walk(exprs, id, visit)));
}

fn ends_turns(body: &[Stmt]) -> bool {
    let mut again = false;
    each_stmt(body, &mut |stmt| again |= matches!(stmt.kind, StmtKind::Continue));
    let leaves =
        |stmt: &Stmt| matches!(stmt.kind, StmtKind::Break | StmtKind::Return(_) | StmtKind::Raise(..));
    !again && body.iter().any(leaves)
}

pub(crate) fn given_again(exprs: &Exprs, body: &[Stmt], name: &Name) -> Option<Span> {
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

fn targets(exprs: &Exprs, id: ExprId, found: &mut Vec<ExprId>) {
    match &exprs[id].kind {
        ExprKind::Tuple(all) | ExprKind::List(all) => all.iter().for_each(|one| targets(exprs, *one, found)),
        ExprKind::Star(of) => targets(exprs, *of, found),
        ExprKind::Name(_) => found.push(id),
        _ => {}
    }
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

pub(crate) fn unread(exprs: &Exprs, body: &[Stmt]) -> BTreeSet<Name> {
    let (mut set, mut is_plain) = (Vec::new(), true);
    let mut read = BTreeSet::new();
    each_stmt(body, &mut |stmt| {
        is_plain &= !is_nested(stmt);
        match &stmt.kind {
            StmtKind::Assign(all, _) => {
                all.iter().for_each(|one| targets(exprs, *one, &mut set));
                let names = all.iter().filter_map(|one| name_of(exprs, *one));
                read.extend(names.cloned());
            }
            StmtKind::For { target, .. } => targets(exprs, *target, &mut set),
            _ => {}
        }
    });
    each_expr(exprs, body, &mut |id| {
        if let ExprKind::Many { over, .. } = &exprs[id].kind {
            over.iter().for_each(|one| targets(exprs, one.target, &mut set));
        }
        is_plain &= !matches!(exprs[id].kind, ExprKind::Lambda(..));
    });
    each_expr(exprs, body, &mut |id| {
        read.extend(name_of(exprs, id).filter(|_| !set.contains(&id)).cloned());
    });
    let names = set.iter().filter_map(|id| name_of(exprs, *id));
    let unread = names.filter(|name| is_plain && !read.contains(*name));
    unread.cloned().collect()
}

pub(crate) fn never_empty(exprs: &Exprs, items: ExprId) -> bool {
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
