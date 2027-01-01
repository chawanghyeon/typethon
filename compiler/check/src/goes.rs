use std::collections::BTreeSet;

use types::syntax::diagnostics::{Edit, Fix, Span};
use types::syntax::{Case, ExprId, ExprKind, Exprs, Function, Literal, Name, Stmt, StmtKind, Try};

use crate::ahead::{Step, path_to, within};
use crate::flow::{each_expr, each_stmt};
use crate::given::{captures, stored};
use crate::world::{PROGRAM, World};

fn never_ends(exprs: &Exprs, stmt: &Stmt) -> bool {
    let StmtKind::While(test, inside) = &stmt.kind else {
        return false;
    };
    let is_true = match &exprs[*test].kind {
        ExprKind::Literal(Literal::Bool(answer)) => *answer,
        ExprKind::Literal(Literal::Int(number)) => *number != 0,
        _ => false,
    };
    let mut breaks = false;
    each_stmt(&inside.body, &mut |stmt| breaks |= matches!(stmt.kind, StmtKind::Break));
    is_true && !breaks
}

fn stops(exprs: &Exprs, stmt: &Stmt) -> bool {
    let falls = |body: &[Stmt]| falls_off(exprs, body);
    match &stmt.kind {
        StmtKind::Return(_) | StmtKind::Raise(..) => true,
        StmtKind::If { then, other, .. } => !falls(then) && !falls(other),
        StmtKind::With { body, .. } => !falls(body),
        StmtKind::While(..) => never_ends(exprs, stmt),
        StmtKind::Try(tried) => tries_end(exprs, tried),
        _ => false,
    }
}

fn tries_end(exprs: &Exprs, tried: &Try) -> bool {
    let falls = |body: &[Stmt]| falls_off(exprs, body);
    let is_last = !tried.last.is_empty() && !falls(&tried.last);
    let through = falls(&tried.body) && falls(&tried.other);
    is_last || (!through && !tried.handlers.iter().any(|handler| falls(&handler.body)))
}

pub(crate) fn falls_off(exprs: &Exprs, body: &[Stmt]) -> bool {
    !body.iter().any(|stmt| stops(exprs, stmt))
}

pub(crate) fn has_yield(exprs: &Exprs, body: &[Stmt]) -> bool {
    let mut found = false;
    each_expr(exprs, body, &mut |id| {
        found |= matches!(exprs[id].kind, ExprKind::Yield(_) | ExprKind::YieldFrom(_));
    });
    found
}

fn gives_value(exprs: &Exprs, function: &Function) -> bool {
    if has_yield(exprs, &function.body) {
        return false;
    }
    let is_none = |id: ExprId| matches!(exprs[id].kind, ExprKind::Literal(Literal::None));
    let last = |id: ExprId| match &exprs[id].kind {
        ExprKind::Binary(_, _, right) => *right,
        _ => id,
    };
    let mut gives = false;
    each_stmt(&function.body, &mut |stmt| gives |= matches!(stmt.kind, StmtKind::Return(Some(_))));
    !function.gives_self && function.result.map_or(gives, |id| !is_none(last(id)))
}

fn leaves_unset(exprs: &Exprs, body: &[Stmt], (stmt, cases): (&Stmt, &[Case])) -> bool {
    let given = |case: &Case| {
        let mut names = stored(exprs, &case.body);
        captures(&case.pattern, &mut names);
        names
    };
    let all = cases.iter().filter(|case| falls_off(exprs, &case.body)).map(given);
    let Some(mut left) = all.reduce(|one, other| one.intersection(&other).cloned().collect()) else {
        return false;
    };
    each_expr(exprs, body, &mut |id| {
        if let Some(name) = exprs[id].name().filter(|_| exprs[id].span.start < stmt.span.start) {
            left.remove(name);
        }
    });
    let mut later: BTreeSet<&Name> = BTreeSet::new();
    each_expr(exprs, body, &mut |id| {
        later.extend(exprs[id].name().filter(|_| exprs[id].span.start >= stmt.span.end));
    });
    left.iter().any(|name| later.contains(name))
}

fn goes_on(exprs: &Exprs, path: &[Step], cases: &[Case]) -> bool {
    let (Some(first), Some(last)) = (path.first(), path.last()) else {
        return false;
    };
    if leaves_unset(exprs, first.block, (last.stmt(), cases)) {
        return false;
    }
    let function = first.parent.and_then(|parent| match &parent.kind {
        StmtKind::Function(function) => Some(function),
        _ => None,
    });
    let loops = path.iter().any(|step| step.parent.is_some_and(|parent| never_ends(exprs, parent)));
    let ends = path.iter().any(|step| !falls_off(exprs, &step.block[step.at + 1..]));
    loops || ends || !function.is_some_and(|function| gives_value(exprs, function))
}

impl World<'_> {
    pub(crate) fn case_added(&self, left: &str, subject: Span) -> Option<Fix> {
        let module = self.units[PROGRAM].module;
        let (exprs, sources) = (&module.exprs, self.input.sources);
        let path = path_to(&module.body, subject.start);
        let path = within(&path);
        let StmtKind::Match(_, cases) = &path.last()?.stmt().kind else {
            return None;
        };
        let last = cases.last().filter(|_| subject.in_program())?;
        let (runs, does) = if goes_on(exprs, path, cases) {
            ("pass", "does nothing")
        } else {
            ("raise NotImplementedError", "raises")
        };
        let indent = sources.indent(last.span)?;
        let text = format!("\n{indent}case {left}:\n{indent}    {runs}");
        let edit = Edit { span: sources.line_end(last.span), text };
        Some(Fix::unsafe_one(format!("add `case {left}:` that {does}"), vec![edit]))
    }
}
