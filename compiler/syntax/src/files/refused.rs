use std::collections::BTreeSet;

use diagnostics::{APART, Code, Diagnostic, Fix, Span};
use ruff_python_ast as py;
use ruff_python_ast::visitor::{Visitor, walk_expr, walk_stmt};
use ruff_text_size::{Ranged, TextRange};

use super::table::{Meant, Table};
use super::{Files, base_of};

pub(super) fn span(range: TextRange) -> Span {
    Span { file: 0, start: range.start().to_u32(), end: range.end().to_u32() }
}

#[derive(Default)]
pub(super) struct Loads(pub(super) BTreeSet<String>);

impl<'a> Visitor<'a> for Loads {
    fn visit_expr(&mut self, expr: &'a py::Expr) {
        if let py::Expr::Name(name) = expr
            && name.ctx.is_load()
        {
            self.0.insert(name.id.to_string());
        }
        walk_expr(self, expr);
    }
}

#[derive(Default)]
struct Outside(Vec<(String, TextRange)>);

impl<'a> Visitor<'a> for Outside {
    fn visit_stmt(&mut self, stmt: &'a py::Stmt) {
        if !matches!(stmt, py::Stmt::FunctionDef(_)) {
            walk_stmt(self, stmt);
        }
    }

    fn visit_expr(&mut self, expr: &'a py::Expr) {
        if let py::Expr::Name(name) = expr {
            self.0.push((name.id.to_string(), name.range));
        }
        walk_expr(self, expr);
    }
}

pub(super) fn without_package(files: &Files, stmt: &py::Stmt) -> Option<Diagnostic> {
    let py::Stmt::ImportFrom(one) = stmt else { return None };
    let file = &files.all[files.of(one.range.start().to_u32())];
    if one.level == 0 || base_of(one, (&file.name, file.is_package)).is_some() {
        return None;
    }
    let text = "attempted relative import with no known parent package, as CPython says";
    let help = "write the name of the file without the dot";
    Some(Diagnostic::new(Code::UnresolvedImport, span(one.range), text).with(Fix::help(help)))
}

#[derive(Default)]
struct Globals(BTreeSet<String>);

impl<'a> Visitor<'a> for Globals {
    fn visit_stmt(&mut self, stmt: &'a py::Stmt) {
        if let py::Stmt::Global(one) = stmt {
            self.0.extend(one.names.iter().map(|name| name.to_string()));
        }
        walk_stmt(self, stmt);
    }
}

pub(super) fn second_copies(files: &Files, body: &[py::Stmt]) -> Vec<Diagnostic> {
    let mut found = Vec::new();
    for stmt in body.iter().filter(|_| files.above.is_some()) {
        let file = files.of(stmt.range().start().to_u32());
        let mut given = Globals::default();
        given.visit_stmt(stmt);
        let class = stmt.as_class_def_stmt().map(|one| (one.name.to_string(), one.name.range));
        let given = given.0.into_iter().map(|name| (name, stmt.range()));
        for (name, range) in class.into_iter().chain(given).filter(|_| file > 0) {
            let home = &files.all[file].name;
            let text = format!(
                "this module would hold a `{name}` of its own, beside the one that Python has in `{home}`"
            );
            let help =
                format!("move `{name}` into the file that is built, which Python then imports it from");
            found.push(Diagnostic::new(Code::InvalidExport, span(range), text).with(Fix::help(help)));
        }
    }
    found
}

impl Table<'_> {
    pub(super) fn misread(&self, meant: &Meant) -> Option<Diagnostic> {
        let Meant::Part(module, name, range) = meant else { return None };
        if !name.starts_with('*') && self.part(module, name).is_none() {
            let text = format!("`{module}` has no `{name}`");
            return Some(Diagnostic::new(Code::UnresolvedImport, span(*range), text));
        }
        let text = format!(
            "a function of `{module}` gives `{name}` another value, which this name does not see in CPython"
        );
        let help = format!("write `import {module}`, and read `{module}.{name}` where it is used");
        let told = Diagnostic::new(Code::UnresolvedImport, span(*range), text).with(Fix::help(help));
        self.is_given(module, name).then_some(told)
    }

    fn too_early(&self, meant: &Meant) -> Option<Diagnostic> {
        let Meant::Part(module, name, range) = meant else { return None };
        let first = self.first_at(module, name)?;
        let text = format!(
            "`{module}` is only partly loaded here, as the files import each other, and `{name}` is defined further down in it, so CPython raises ImportError"
        );
        let help = format!("import `{name}` inside the function that uses it, or move it to a third file");
        let told = Diagnostic::new(Code::UnresolvedImport, span(*range), text).with(Fix::help(help));
        (first > range.start().to_u32()).then_some(told)
    }

    pub(super) fn errors(&self, body: &[py::Stmt]) -> Vec<Diagnostic> {
        let mut found: Vec<Diagnostic> = self.imports().filter_map(|meant| self.misread(meant)).collect();
        for stmt in body {
            let early = self.imports_of(stmt);
            found.extend(early.values().filter_map(|meant| self.too_early(meant)));
        }
        for (name, range) in self.given_again(body) {
            let text = format!(
                "`{name}` is imported from another file, and CPython would give this file a `{name}` of its own here"
            );
            let help = "give this value another name";
            found.push(Diagnostic::new(Code::NameConflict, span(range), text).with(Fix::help(help)));
        }
        found
    }

    pub(super) fn changed_read(&self, stmt: &py::Stmt, own: &str) -> Option<Diagnostic> {
        let mut read = Outside::default();
        read.visit_stmt(stmt);
        let is_other = |name: &str| name.split_once(APART).is_some_and(|(home, _)| home != own);
        let (name, range) = read.0.into_iter().find(|(name, _)| is_other(name) && self.is_moving(name))?;
        let name = diagnostics::own_part(&name);
        let text = format!(
            "`{own}` reads `{name}` as it loads, and only an import inside a function loads it, when `{name}` may have changed"
        );
        let help = format!("import `{own}` at the top of a file, or read `{name}` inside a function");
        Some(Diagnostic::new(Code::UnsupportedSyntax, span(range), text).with(Fix::help(help)))
    }
}
