use std::collections::{BTreeMap, BTreeSet};

use diagnostics::{Code, Diagnostic, Fix, Span};
use ruff_python_ast as py;
use ruff_python_ast::visitor::{Visitor, walk_expr, walk_stmt};
use ruff_text_size::Ranged;

use super::bound::imported;

const OUTSIDE: [&str; 2] = ["environ", "getenv"];
const LOUD: [&str; 5] = ["print", "input", "open", "exec", "breakpoint"];
const QUIET: [&str; 6] = ["get", "compile", "getLogger", "join", "dirname", "basename"];

#[derive(Default)]
pub(super) struct Quiet<'a> {
    defined: BTreeMap<&'a str, &'a py::StmtFunctionDef>,
    imported: BTreeSet<String>,
    asked: BTreeSet<&'a str>,
    loud: Option<Span>,
}

fn last(func: &py::Expr) -> Option<(&str, bool)> {
    match func {
        py::Expr::Name(name) => Some((name.id.as_str(), true)),
        py::Expr::Attribute(of) => Some((of.attr.as_str(), false)),
        _ => None,
    }
}

fn root(expr: &py::Expr) -> Option<&str> {
    match expr {
        py::Expr::Name(name) => Some(name.id.as_str()),
        py::Expr::Attribute(of) => root(&of.value),
        py::Expr::Subscript(of) => root(&of.value),
        py::Expr::Call(call) => root(&call.func),
        _ => None,
    }
}

impl<'a> Quiet<'a> {
    pub(super) fn of(body: impl Iterator<Item = &'a py::Stmt>) -> Self {
        let mut found = Self::default();
        for stmt in body {
            match stmt {
                py::Stmt::FunctionDef(one) => found.defines(one),
                py::Stmt::ClassDef(one) => {
                    one.body
                        .iter()
                        .filter_map(|stmt| stmt.as_function_def_stmt())
                        .for_each(|one| found.defines(one));
                }
                py::Stmt::Import(one) => {
                    found.imported.extend(one.names.iter().map(|one| imported(one).to_owned()))
                }
                py::Stmt::ImportFrom(one) => {
                    found.imported.extend(one.names.iter().map(|one| imported(one).to_owned()));
                }
                _ => {}
            }
        }
        found
    }

    fn defines(&mut self, one: &'a py::StmtFunctionDef) {
        self.defined.insert(one.name.as_str(), one);
    }

    pub(super) fn told(mut self, stmt: &'a py::Stmt, name: &str) -> Option<Diagnostic> {
        match stmt {
            py::Stmt::Expr(one) if one.value.is_string_literal_expr() => {}
            py::Stmt::Assign(_)
            | py::Stmt::AnnAssign(_)
            | py::Stmt::FunctionDef(_)
            | py::Stmt::ClassDef(_)
            | py::Stmt::Import(_)
            | py::Stmt::ImportFrom(_)
            | py::Stmt::If(_)
            | py::Stmt::Try(_)
            | py::Stmt::Pass(_) => self.visit_stmt(stmt),
            _ => self.hears(stmt),
        }
        let text = format!("this runs when `{name}` loads, and only an import inside a function loads it");
        let help = format!("import `{name}` at the top of a file, or move this into a function");
        Some(Diagnostic::new(Code::UnsupportedSyntax, self.loud?, text).with(Fix::help(help)))
    }

    fn hears(&mut self, of: &impl Ranged) {
        let range = of.range();
        self.loud = Some(Span { file: 0, start: range.start().to_u32(), end: range.end().to_u32() });
    }

    fn is_quiet(&mut self, call: &'a py::ExprCall) -> bool {
        let Some((name, is_plain)) = last(&call.func) else { return false };
        if let Some(defined) = self.defined.get(name) {
            if self.asked.insert(name) {
                defined.body.iter().for_each(|stmt| self.visit_stmt(stmt));
            }
            return true;
        }
        let is_class = name.trim_start_matches('_').starts_with(char::is_uppercase);
        let is_outside = |of: &str| !is_plain && self.imported.contains(of) && !QUIET.contains(&name);
        let is_known = !root(&call.func).is_some_and(is_outside);
        is_class || is_known && !LOUD.contains(&name) && !(is_plain && self.imported.contains(name))
    }
}

impl<'a> Visitor<'a> for Quiet<'a> {
    fn visit_stmt(&mut self, stmt: &'a py::Stmt) {
        match stmt {
            py::Stmt::FunctionDef(one)
                if one.name.as_str() == "__post_init__" || one.name.as_str() == "__init__" =>
            {
                one.body.iter().for_each(|stmt| self.visit_stmt(stmt));
            }
            py::Stmt::FunctionDef(_) => {}
            py::Stmt::ClassDef(one) => one.body.iter().for_each(|stmt| self.visit_stmt(stmt)),
            _ => walk_stmt(self, stmt),
        }
    }

    fn visit_expr(&mut self, expr: &'a py::Expr) {
        if let py::Expr::Call(call) = expr
            && !self.is_quiet(call)
        {
            self.hears(call);
        } else if last(expr).is_some_and(|(name, _)| OUTSIDE.contains(&name)) {
            self.hears(expr);
        }
        walk_expr(self, expr);
    }
}
