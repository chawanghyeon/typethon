use std::collections::{BTreeMap, BTreeSet};

use diagnostics::APART;
use ruff_python_ast as py;
use ruff_python_ast::visitor::transformer::Transformer;
use ruff_python_ast::visitor::{Visitor, walk_expr, walk_stmt};
use ruff_text_size::{Ranged, TextRange};

use crate::files::{Every, Meant, Scoped, is_above};

#[derive(Default)]
pub(crate) struct Given(BTreeMap<String, BTreeSet<String>>);

#[derive(Default)]
pub(crate) struct Lifted {
    pub(crate) names: BTreeMap<String, Meant>,
    pub(crate) imports: BTreeMap<String, py::Stmt>,
    pub(crate) gone: Vec<TextRange>,
}

pub(crate) fn bound(one: &py::Alias) -> &str {
    one.asname.as_ref().unwrap_or(&one.name)
}

pub(crate) fn homes(stmt: &py::Stmt) -> Vec<(&py::Alias, String)> {
    match stmt {
        py::Stmt::Import(one) => one.names.iter().map(|one| (one, one.name.to_string())).collect(),
        py::Stmt::ImportFrom(from) if from.level == 0 => {
            let home = from.module.as_ref().map_or("", |name| name.as_str());
            from.names.iter().map(|one| (one, format!("{home}.{}", one.name))).collect()
        }
        _ => Vec::new(),
    }
}

impl Given {
    pub(crate) fn of(function: &py::StmtFunctionDef) -> Self {
        let mut given = Self::default();
        function.body.iter().for_each(|stmt| given.visit_stmt(stmt));
        function.parameters.iter().for_each(|one| given.add(one.name(), ""));
        given
    }

    pub(crate) fn shared(&self) -> impl Iterator<Item = &str> {
        self.0.iter().filter(|(_, homes)| homes.len() > 1).map(|(name, _)| name.as_str())
    }

    fn is_shared(&self, name: &str) -> bool {
        self.0.get(name).is_some_and(|homes| homes.len() > 1)
    }

    fn add(&mut self, name: &str, home: &str) {
        self.0.entry(name.to_owned()).or_default().insert(home.to_owned());
    }
}

impl<'a> Visitor<'a> for Given {
    fn visit_stmt(&mut self, stmt: &'a py::Stmt) {
        homes(stmt).iter().for_each(|(one, home)| self.add(bound(one), home));
        match stmt {
            py::Stmt::FunctionDef(one) => self.add(&one.name, ""),
            py::Stmt::ClassDef(one) => self.add(&one.name, ""),
            _ => walk_stmt(self, stmt),
        }
    }

    fn visit_expr(&mut self, expr: &'a py::Expr) {
        if let py::Expr::Name(name) = expr
            && !name.ctx.is_load()
        {
            self.add(&name.id, "");
        }
        walk_expr(self, expr);
    }
}

pub(crate) fn lifted_name(one: &py::Alias, home: &str) -> String {
    format!("{home}{APART}{}", bound(one))
}

fn alone(stmt: &py::Stmt, one: &py::Alias, name: Option<&str>) -> py::Stmt {
    let mut alias = one.clone();
    alias.asname = name.map(|name| py::Identifier::new(name, one.range));
    let mut made = stmt.clone();
    match &mut made {
        py::Stmt::Import(all) => all.names = vec![alias],
        py::Stmt::ImportFrom(all) => all.names = vec![alias],
        _ => {}
    }
    made
}

impl Lifted {
    pub(crate) fn of(given: &Given, imports: &[&py::Stmt]) -> Self {
        let mut found = Self::default();
        for stmt in imports {
            let all = homes(stmt);
            let is_shared = all.iter().any(|(one, _)| given.is_shared(bound(one)));
            if all.is_empty() || is_shared && stmt.is_import_stmt() {
                continue;
            }
            found.gone.push(stmt.range());
            for (one, home) in all {
                let is_path = one.asname.is_none() && one.name.contains('.') && stmt.is_import_stmt();
                let name = lifted_name(one, &home);
                let kept = alone(stmt, one, (!is_path).then_some(name.as_str()));
                if !is_path && !given.is_shared(bound(one)) {
                    found.names.insert(bound(one).to_owned(), Meant::Own(name.clone()));
                }
                found.imports.entry(name).or_insert(kept);
            }
        }
        found
    }
}

pub(crate) fn hoisted(text: &str, body: &mut py::Suite) {
    let mut inside = Every::default();
    body.iter().for_each(|stmt| inside.visit_stmt(stmt));
    if inside.0.is_empty() {
        return;
    }
    let scoped = Scoped::new(None, 0, text);
    scoped.visit_body(body);
    let at = body.iter().take_while(|stmt| is_above(stmt)).count();
    body.splice(at..at, scoped.lifted.take().into_values());
}
