use std::collections::BTreeSet;

use types::syntax::{self as ast, ExprKind as AstKind, Name, PatternKind, StmtKind as Ast};

use crate::flow::{each_expr, each_stmt};

fn given_in(exprs: &ast::Exprs, id: ast::ExprId, found: &mut BTreeSet<Name>) {
    if let AstKind::Named(target, _) = &exprs[id].kind {
        names_in(exprs, *target, found);
    }
}

pub(crate) fn given_by(exprs: &ast::Exprs, whole: &[ast::ExprId]) -> Vec<Name> {
    let mut found = BTreeSet::new();
    whole.iter().for_each(|id| crate::flow::walk(exprs, *id, &mut |id| given_in(exprs, id, &mut found)));
    found.into_iter().collect()
}

pub(crate) fn given_by_parts(exprs: &ast::Exprs, body: &[ast::Stmt], name: &Name) -> bool {
    let mut found = crate::nested::given_outside(body);
    each_expr(exprs, body, &mut |id| given_in(exprs, id, &mut found));
    found.contains(name)
}

pub(crate) fn stored(exprs: &ast::Exprs, body: &[ast::Stmt]) -> BTreeSet<Name> {
    let mut found = BTreeSet::new();
    each_expr(exprs, body, &mut |id| given_in(exprs, id, &mut found));
    each_stmt(body, &mut |stmt| found.extend(stored_here(exprs, stmt)));
    found
}

pub(crate) fn stored_here(exprs: &ast::Exprs, stmt: &ast::Stmt) -> BTreeSet<Name> {
    let mut found = BTreeSet::new();
    let targets = match &stmt.kind {
        Ast::Assign(targets, _) => targets.clone(),
        Ast::Annotated { target, .. } | Ast::Augmented(target, ..) | Ast::For { target, .. } => {
            vec![*target]
        }
        _ => Vec::new(),
    };
    targets.into_iter().for_each(|target| names_in(exprs, target, &mut found));
    match &stmt.kind {
        Ast::Try(tried) => {
            found.extend(tried.handlers.iter().filter_map(|handler| handler.name.clone()));
        }
        Ast::Match(_, cases) => {
            cases.iter().for_each(|case| captures(&case.pattern, &mut found));
        }
        Ast::With { items, .. } => {
            let targets = items.iter().filter_map(|(_, target)| *target);
            targets.for_each(|target| names_in(exprs, target, &mut found));
        }
        _ => {}
    }
    found
}

pub(crate) fn captures(pattern: &ast::Pattern, found: &mut BTreeSet<Name>) {
    let inner: Vec<&ast::Pattern> = match &pattern.kind {
        PatternKind::Capture(name, inner) => {
            found.extend(name.clone());
            inner.iter().map(|inner| &**inner).collect()
        }
        PatternKind::Star(name) => {
            found.extend(name.clone());
            Vec::new()
        }
        PatternKind::Mapping(rows, rest) => {
            found.extend(rest.clone());
            rows.iter().map(|(_, value)| value).collect()
        }
        PatternKind::Class { args, named, .. } => {
            args.iter().chain(named.iter().map(|(_, value)| value)).collect()
        }
        PatternKind::Or(all) | PatternKind::Sequence(all) => all.iter().collect(),
        PatternKind::Value(_) => Vec::new(),
    };
    inner.into_iter().for_each(|inner| captures(inner, found));
}

pub(crate) fn names_in(exprs: &ast::Exprs, target: ast::ExprId, found: &mut BTreeSet<Name>) {
    match &exprs[target].kind {
        AstKind::Name(name) => {
            found.insert(name.clone());
        }
        AstKind::Tuple(all) | AstKind::List(all) => {
            all.iter().for_each(|one| names_in(exprs, *one, found));
        }
        AstKind::Star(of) => names_in(exprs, *of, found),
        _ => {}
    }
}
