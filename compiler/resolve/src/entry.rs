use types::syntax::diagnostics::{Code, Diagnostic, Edit, Fix, Span};
use types::syntax::{Compare, ExprId, ExprKind, Exprs, Literal, Stmt, StmtKind};

use crate::{File, Resolved};

const GUARD: &str = "`if __name__ == \"__main__\"` guard";
const WRITTEN: &str = "if __name__ == \"__main__\":\n    main()\n";

fn is_name(exprs: &Exprs, id: ExprId) -> bool {
    matches!(&exprs[id].kind, ExprKind::Name(name) if &**name == "__name__")
}

fn is_main(exprs: &Exprs, id: ExprId) -> bool {
    matches!(&exprs[id].kind, ExprKind::Literal(Literal::Str(text)) if &**text == "__main__")
}

pub(crate) fn tests_name(exprs: &Exprs, test: ExprId) -> bool {
    match &exprs[test].kind {
        ExprKind::Compare(left, rest) => {
            is_name(exprs, *left) || rest.iter().any(|(_, right)| is_name(exprs, *right))
        }
        _ => false,
    }
}

fn is_guard(exprs: &Exprs, test: ExprId) -> bool {
    let ExprKind::Compare(left, rest) = &exprs[test].kind else {
        return false;
    };
    matches!(rest.as_slice(), [(Compare::Eq, right)] if is_name(exprs, *left) && is_main(exprs, *right))
}

struct Guard<'a> {
    at: usize,
    stmt: &'a Stmt,
    body: &'a [Stmt],
    well_formed: bool,
}

fn guards<'a>(file: &File<'a>) -> Vec<Guard<'a>> {
    let exprs = &file.module.exprs;
    let mut found = Vec::new();
    for (at, stmt) in file.module.body.iter().enumerate() {
        if let StmtKind::If { test, then, other } = &stmt.kind
            && tests_name(exprs, *test)
        {
            let well_formed = is_guard(exprs, *test) && other.is_empty();
            found.push(Guard { at, stmt, body: then, well_formed });
        }
    }
    found
}

pub(crate) fn guard<'a>(file: &mut File<'a>, found: &mut Resolved<'a>) {
    let guards = guards(file);
    let mut error = wrong(file, &guards);
    if file.is_program && error.is_none() {
        error = absent(file, &guards, matches!(found.bound("main"), Some(crate::Bound::Function(_))));
    }
    match error {
        Some(error) => file.errors.push(error),
        None => found.guard = guards.first().map(|only| only.body),
    }
}

fn wrong(file: &File, guards: &[Guard]) -> Option<Diagnostic> {
    if let Some(wrong) = guards.iter().find(|g| !g.well_formed) {
        return Some(other_way(wrong));
    }
    match guards {
        [first, second, ..] => Some(twice(file, first, second)),
        [only] if file.is_program => misplaced(file, only),
        _ => None,
    }
}

fn absent(file: &File, guards: &[Guard], has_main: bool) -> Option<Diagnostic> {
    let start = file.module.span.at_start();
    let is_called = |guard: &Guard| guard.body.iter().any(|s| calls_main(&file.module.exprs, s));
    if !has_main && guards.first().is_none_or(is_called) {
        return Some(Diagnostic::new(Code::InvalidEntryPoint, start, "missing `def main() -> None`"));
    }
    guards.is_empty().then(|| missing(file, start))
}

fn calls_main(exprs: &Exprs, stmt: &Stmt) -> bool {
    let StmtKind::Expr(id) = &stmt.kind else {
        return false;
    };
    let ExprKind::Call(call) = &exprs[*id].kind else {
        return false;
    };
    matches!(&exprs[call.callee].kind, ExprKind::Name(name) if &**name == "main")
}

fn other_way(guard: &Guard) -> Diagnostic {
    let text = format!("a module tests `__name__` only in the {GUARD}, without an `else`");
    let edit = Edit { span: guard.stmt.span, text: WRITTEN.trim_end().to_owned() };
    Diagnostic::new(Code::InvalidEntryPoint, guard.stmt.span, text)
        .with(Fix::unsafe_one(format!("write the {GUARD}"), vec![edit]))
}

fn whole_lines(file: &File, span: Span) -> Span {
    let rest = file.sources.text(Span { start: span.end, end: file.module.span.end, ..span });
    let blank = rest.len() - rest.trim_start_matches(['\n', ' ']).len();
    Span { end: span.end + types::syntax::diagnostics::small(blank), ..span }
}

fn twice(file: &File, first: &Guard, second: &Guard) -> Diagnostic {
    let same = first.body.iter().chain(second.body).all(|s| calls_main(&file.module.exprs, s));
    let edits = |guard: &Guard| vec![Edit { span: whole_lines(file, guard.stmt.span), text: String::new() }];
    if same {
        let text = format!("the {GUARD} appears twice; CPython would run `main` twice");
        let fix = Fix::unsafe_one(format!("remove the second {GUARD}"), edits(second));
        return Diagnostic::new(Code::InvalidEntryPoint, second.stmt.span, text).with(fix);
    }
    let mut joined = edits(first);
    if let (Some(one), Some(last), Some(into)) = (first.body.first(), first.body.last(), second.body.first())
    {
        let moved = file.sources.text(one.span.to(last.span)).to_owned();
        joined.push(Edit { span: into.span.at_start(), text: format!("{moved}\n    ") });
    }
    let text = format!("the {GUARD} appears twice; a program has one");
    let fix = Fix::unsafe_one(format!("write the statements of both in the second {GUARD}"), joined);
    Diagnostic::new(Code::InvalidEntryPoint, second.stmt.span, text).with(fix)
}

fn misplaced(file: &File, guard: &Guard) -> Option<Diagnostic> {
    if guard.at + 1 == file.module.body.len() {
        return None;
    }
    let text = format!(
        "the {GUARD} must be the last statement; CPython runs it before the definitions below it exist"
    );
    let moved = file.sources.text(guard.stmt.span);
    let edits = vec![
        Edit { span: whole_lines(file, guard.stmt.span), text: String::new() },
        Edit { span: file.module.span.at_end(), text: format!("\n\n{moved}\n") },
    ];
    let fix = Fix::unsafe_one(format!("move the {GUARD} to the end"), edits);
    Some(Diagnostic::new(Code::InvalidEntryPoint, guard.stmt.span, text).with(fix))
}

fn missing(file: &File, start: Span) -> Diagnostic {
    let text = format!("the program has no {GUARD}, so CPython never runs `main`");
    let edit = Edit { span: file.module.span.at_end(), text: format!("\n\n{WRITTEN}") };
    Diagnostic::new(Code::InvalidEntryPoint, start, text)
        .with(Fix::safe(format!("add the {GUARD} as the last statement"), vec![edit]))
}
