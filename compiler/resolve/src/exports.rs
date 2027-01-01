use types::syntax::diagnostics::{Code, Diagnostic, Edit, Fix, Span};
use types::syntax::{ExprId, ExprKind, Exprs, Literal, Stmt, StmtKind};

use crate::{File, Resolved, names::Bound};

fn listed(exprs: &Exprs, stmt: &Stmt) -> Option<ExprId> {
    let (target, value) = match &stmt.kind {
        StmtKind::Assign(targets, value) => (*targets.first()?, *value),
        StmtKind::Annotated { target, value: Some(value), .. } => (*target, *value),
        _ => return None,
    };
    exprs[target].name().filter(|name| ***name == *"__all__").map(|_| value)
}

fn text(exprs: &Exprs, id: ExprId) -> Option<&str> {
    match &exprs[id].kind {
        ExprKind::Literal(Literal::Str(text)) => Some(text),
        _ => None,
    }
}

fn without(file: &File, (value, items): (ExprId, &[ExprId]), (at, gone): (usize, &[&str])) -> Edit {
    let exprs = &file.module.exprs;
    let is_tuple = matches!(exprs[value].kind, ExprKind::Tuple(_));
    let kept: Vec<ExprId> = items
        .iter()
        .copied()
        .filter(|id| !text(exprs, *id).is_some_and(|name| gone.contains(&name)))
        .collect();
    let whole = exprs[value].span;
    let span = |at: usize| exprs[items[at]].span;
    match kept[..] {
        [only] if is_tuple => {
            Edit { span: whole, text: format!("({},)", file.sources.text(exprs[only].span)) }
        }
        [] => Edit { span: whole, text: if is_tuple { "()" } else { "[]" }.to_owned() },
        _ if at + 1 < items.len() => {
            Edit { span: Span { end: span(at + 1).start, ..span(at) }, text: String::new() }
        }
        _ => {
            let start = at.checked_sub(1).map_or(span(at).start, |before| span(before).end);
            Edit { span: Span { start, ..span(at) }, text: String::new() }
        }
    }
}

fn list(exprs: &Exprs, value: ExprId) -> &[ExprId] {
    match &exprs[value].kind {
        ExprKind::List(all) | ExprKind::Tuple(all) => all,
        _ => &[],
    }
}

fn problems(file: &File, found: &Resolved, value: ExprId) -> Vec<Diagnostic> {
    let exprs = &file.module.exprs;
    let items = list(exprs, value);
    let names: Vec<&str> = items.iter().filter_map(|id| text(exprs, *id)).collect();
    let is_known = |name: &str| found.bound(name).is_some() || found.is_failed(name);
    let missing: Vec<&str> = names.iter().copied().filter(|name| !is_known(name)).collect();
    let is_held = |name: &str| {
        let value = found.value(name).map(|at| &found.values[at]);
        !file.is_program
            && matches!(found.bound(name), Some(Bound::Value(_)))
            && value.is_some_and(|value| value.start.is_none())
    };
    let mut told = Vec::new();
    for (at, name) in names.iter().enumerate() {
        let (why, gone) = if missing.contains(name) {
            ("is not defined at the top level of the module", missing.clone())
        } else if is_held(name) {
            let why = "is not a top-level function, class, exception or constant, which are what Python can take \
                       from a compiled module";
            (why, vec![*name])
        } else {
            continue;
        };
        let edit = without(file, (value, items), (at, &gone));
        let fix = Fix::unsafe_one(format!("take \"{name}\" out of `__all__`"), vec![edit]);
        let text = format!("`{name}` in `__all__` {why}");
        told.push(Diagnostic::new(Code::InvalidTopLevel, exprs[items[at]].span, text).with(fix));
    }
    told
}

pub(crate) fn exports(file: &mut File, found: &Resolved) {
    let exprs = &file.module.exprs;
    let mut told = Vec::new();
    let mut is_set = false;
    for stmt in &file.module.body {
        let Some(value) = listed(exprs, stmt).filter(|_| stmt.span.in_program()) else { continue };
        if is_set {
            let fix = Fix::help("list every exported name once");
            told.push(
                Diagnostic::new(Code::InvalidTopLevel, stmt.span, "`__all__` is already set").with(fix),
            );
            continue;
        }
        is_set = true;
        if list(exprs, value).iter().any(|id| text(exprs, *id).is_none()) {
            let why = "`__all__` is a list of names as string literals";
            told.push(Diagnostic::new(Code::InvalidTopLevel, stmt.span, why));
            continue;
        }
        told.extend(problems(file, found, value));
    }
    file.errors.extend(told);
}
