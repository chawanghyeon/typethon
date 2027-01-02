use std::collections::BTreeSet;

use ruff_python_ast as py;
use ruff_python_ast::visitor::{Visitor, walk_except_handler, walk_expr, walk_pattern, walk_stmt};

#[derive(Default)]
pub(super) struct Bound {
    pub(super) names: BTreeSet<String>,
    pub(super) outside: BTreeSet<String>,
    pub(super) made: BTreeSet<String>,
    pub(super) added: BTreeSet<String>,
    depth: usize,
}

impl Bound {
    pub(super) fn of<'a>(body: impl Iterator<Item = &'a py::Stmt>) -> Self {
        let mut found = Self::default();
        body.for_each(|stmt| found.visit_stmt(stmt));
        found.names.retain(|name| !found.outside.contains(name));
        found
    }

    fn add(&mut self, name: &str) {
        self.names.insert(name.to_owned());
        self.made.insert(name.to_owned());
    }
}

pub(super) fn imported(alias: &py::Alias) -> &str {
    let whole = alias.asname.as_ref().unwrap_or(&alias.name).as_str();
    whole.split('.').next().unwrap_or(whole)
}

pub(super) fn targets(generators: &[py::Comprehension]) -> BTreeSet<String> {
    let mut found = Bound::default();
    generators.iter().for_each(|one| found.visit_expr(&one.target));
    found.names
}

pub(super) fn params(of: &py::Parameters) -> BTreeSet<String> {
    of.iter().map(|one| one.name().to_string()).collect()
}

impl<'a> Visitor<'a> for Bound {
    fn visit_stmt(&mut self, stmt: &'a py::Stmt) {
        match stmt {
            py::Stmt::FunctionDef(one) => self.add(&one.name),
            py::Stmt::ClassDef(one) => self.add(&one.name),
            py::Stmt::Import(one) => self.names.extend(one.names.iter().map(|one| imported(one).to_owned())),
            py::Stmt::ImportFrom(one) => {
                self.names.extend(one.names.iter().map(|one| imported(one).to_owned()));
            }
            py::Stmt::Global(one) => self.outside.extend(one.names.iter().map(|name| name.to_string())),
            py::Stmt::Nonlocal(one) => self.outside.extend(one.names.iter().map(|name| name.to_string())),
            py::Stmt::AugAssign(one) => {
                if let py::Expr::Name(name) = &*one.target {
                    self.names.insert(name.id.to_string());
                    self.added.insert(name.id.to_string());
                }
                self.visit_expr(&one.value);
            }
            _ => walk_stmt(self, stmt),
        }
    }

    fn visit_expr(&mut self, expr: &'a py::Expr) {
        match expr {
            py::Expr::Name(name) if self.depth == 0 && !name.ctx.is_load() => self.add(&name.id),
            py::Expr::Lambda(_) => {}
            py::Expr::Named(one) => {
                one.target.as_name_expr().into_iter().for_each(|name| self.add(&name.id));
                self.visit_expr(&one.value);
            }
            py::Expr::ListComp(_) | py::Expr::SetComp(_) | py::Expr::DictComp(_) | py::Expr::Generator(_) => {
                self.depth += 1;
                walk_expr(self, expr);
                self.depth -= 1;
            }
            _ => walk_expr(self, expr),
        }
    }

    fn visit_except_handler(&mut self, one: &'a py::ExceptHandler) {
        let py::ExceptHandler::ExceptHandler(handler) = one;
        handler.name.iter().for_each(|name| self.add(name));
        walk_except_handler(self, one);
    }

    fn visit_pattern(&mut self, pattern: &'a py::Pattern) {
        let name = match pattern {
            py::Pattern::MatchAs(one) => one.name.as_ref(),
            py::Pattern::MatchStar(one) => one.name.as_ref(),
            py::Pattern::MatchMapping(one) => one.rest.as_ref(),
            _ => None,
        };
        name.into_iter().for_each(|name| self.add(name));
        walk_pattern(self, pattern);
    }
}

#[derive(Default)]
pub(super) struct Inner<'a>(pub(super) Vec<&'a py::Stmt>);

impl<'a> Visitor<'a> for Inner<'a> {
    fn visit_stmt(&mut self, stmt: &'a py::Stmt) {
        match stmt {
            py::Stmt::Import(_) | py::Stmt::ImportFrom(_) => self.0.push(stmt),
            py::Stmt::FunctionDef(_) | py::Stmt::ClassDef(_) => {}
            _ => walk_stmt(self, stmt),
        }
    }
}

#[derive(Default)]
pub(crate) struct Every(pub(crate) Vec<py::Stmt>, usize);

impl<'a> Visitor<'a> for Every {
    fn visit_stmt(&mut self, stmt: &'a py::Stmt) {
        let is_import = matches!(stmt, py::Stmt::Import(_) | py::Stmt::ImportFrom(_));
        if is_import && self.1 > 0 {
            self.0.push(stmt.clone());
        }
        let opens = usize::from(matches!(stmt, py::Stmt::FunctionDef(_)));
        self.1 += opens;
        walk_stmt(self, stmt);
        self.1 -= opens;
    }
}

#[derive(Default)]
pub(super) struct Given {
    pub(super) made: BTreeSet<String>,
    pub(super) added: BTreeSet<String>,
}

impl<'a> Visitor<'a> for Given {
    fn visit_stmt(&mut self, stmt: &'a py::Stmt) {
        if let py::Stmt::FunctionDef(one) = stmt {
            let mut inside = Bound::default();
            one.body.iter().for_each(|stmt| inside.visit_stmt(stmt));
            self.made.extend(inside.made.intersection(&inside.outside).cloned());
            self.added.extend(inside.added.intersection(&inside.outside).cloned());
        }
        walk_stmt(self, stmt);
    }
}
