use diagnostics::Diagnostic;
use ruff_python_ast as py;
use ruff_python_ast::visitor::transformer::Transformer;
use ruff_text_size::Ranged;

use super::quiet::Quiet;
use super::refused::{second_copies, without_package};
use super::scoped::Scoped;
use super::table::{Table, docs_of, is_listing};
use super::{Files, is_guard};

pub(crate) fn linked(files: &Files, text: &str, body: &mut py::Suite) -> Vec<Diagnostic> {
    let outside: Vec<Diagnostic> = body
        .iter()
        .filter_map(|stmt| without_package(files, stmt))
        .chain(second_copies(files, body))
        .collect();
    if files.all.len() < 2 || !outside.is_empty() {
        return outside;
    }
    let table = Table::of(files, body);
    let mut errors = table.errors(body);
    let mut out = py::Suite::new();
    let all = std::mem::take(body);
    for as_written in &all {
        let file = files.of(as_written.range().start().to_u32());
        let name = files.all[file].is_late.then_some(&files.all[file].name);
        if let Some(name) = name {
            errors.extend(Quiet::of(body_of(files, file, &all)).told(as_written, name));
        }
        let Some(stmt) = one_linked((&table, file), as_written, text, &mut errors) else { continue };
        errors.extend(name.and_then(|name| table.changed_read(&stmt, name)));
        out.push(stmt);
    }
    *body = out;
    errors.sort_by_key(|error| error.span);
    errors
}

fn one_linked(
    (table, file): (&Table, usize),
    as_written: &py::Stmt,
    text: &str,
    errors: &mut Vec<Diagnostic>,
) -> Option<py::Stmt> {
    let mut stmt = as_written.clone();
    let is_left = file > 0 && (is_guard(&stmt) || is_listing(&stmt) || docs_of(&stmt).is_some());
    if is_left || !kept(table, file, &mut stmt) {
        return None;
    }
    let scoped = Scoped::new(Some(table), file, text);
    scoped.visit_stmt(&mut stmt);
    errors.append(&mut scoped.errors.take());
    if file == 0 && is_listing(&stmt) {
        table.keep_own(&mut stmt);
    }
    Some(stmt)
}

fn body_of<'a>(files: &Files, file: usize, all: &'a [py::Stmt]) -> impl Iterator<Item = &'a py::Stmt> {
    let is_own = move |stmt: &&py::Stmt| files.of(stmt.range().start().to_u32()) == file;
    all.iter().filter(is_own)
}

pub(super) fn kept(table: &Table, file: usize, stmt: &mut py::Stmt) -> bool {
    let inside = match stmt {
        py::Stmt::Import(one) => {
            one.names.retain(|one| !table.is_known_module(&one.name));
            return !one.names.is_empty();
        }
        py::Stmt::ImportFrom(_) => return table.is_project(file, stmt).is_none(),
        py::Stmt::If(one) if super::is_typing_only(&one.test) => &mut one.body,
        py::Stmt::Try(one) => &mut one.body,
        _ => return true,
    };
    inside.retain_mut(|stmt| kept(table, file, stmt));
    !inside.is_empty()
}
