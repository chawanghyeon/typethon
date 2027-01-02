use std::collections::{BTreeMap, BTreeSet};

use diagnostics::Span;
use ruff_python_ast as py;
use ruff_python_ast::visitor::{Visitor, walk_expr, walk_parameter, walk_stmt};

use crate::tree::{Import, ImportName, Name, Stmt, StmtKind};

const LANGUAGE: [&str; 4] = ["abc", "dataclasses", "typethon", "typing"];

pub(crate) fn is_language(module: &str) -> bool {
    LANGUAGE.contains(&module)
}

pub const FORMS: [&str; 14] = [
    "AsyncGenerator",
    "AsyncIterator",
    "Awaitable",
    "Callable",
    "Coroutine",
    "Generator",
    "Iterable",
    "Iterator",
    "Mapping",
    "MutableMapping",
    "MutableSequence",
    "MutableSet",
    "Sequence",
    "Set",
];

#[derive(Default)]
struct Names {
    bound: BTreeSet<String>,
    twice: BTreeSet<String>,
    outside: BTreeSet<String>,
    depth: usize,
    read: BTreeSet<String>,
}

impl Names {
    fn binds(&mut self, name: &str) {
        if !self.bound.insert(name.to_owned()) {
            self.twice.insert(name.to_owned());
        }
        if self.depth == 0 {
            self.outside.insert(name.to_owned());
        }
    }
}

impl<'a> Visitor<'a> for Names {
    fn visit_stmt(&mut self, stmt: &'a py::Stmt) {
        let own = match stmt {
            py::Stmt::FunctionDef(one) => Some(&one.name),
            py::Stmt::ClassDef(one) => Some(&one.name),
            _ => None,
        };
        own.into_iter().for_each(|name| self.binds(name));
        self.depth += usize::from(own.is_some());
        walk_stmt(self, stmt);
        self.depth -= usize::from(own.is_some());
    }

    fn visit_expr(&mut self, expr: &'a py::Expr) {
        if let py::Expr::Name(name) = expr {
            if name.ctx.is_load() {
                self.read.insert(name.id.to_string());
            } else {
                self.binds(&name.id);
            }
        }
        walk_expr(self, expr);
    }

    fn visit_parameter(&mut self, parameter: &'a py::Parameter) {
        self.binds(&parameter.name);
        walk_parameter(self, parameter);
    }
}

#[derive(Default)]
pub(crate) struct Imported {
    modules: BTreeMap<String, String>,
    parts: BTreeMap<String, (String, String)>,
    names: Names,
    defined: BTreeSet<String>,
    added: BTreeMap<(String, String), (Name, Span)>,
    pub(crate) in_bases: bool,
}

fn dotted(expr: &py::Expr) -> Option<String> {
    match expr {
        py::Expr::Name(name) => Some(name.id.to_string()),
        py::Expr::Attribute(e) => Some(format!("{}.{}", dotted(&e.value)?, e.attr)),
        _ => None,
    }
}

impl Imported {
    pub(crate) fn of(body: &[py::Stmt]) -> Self {
        let mut found = Self::default();
        for stmt in body {
            found.names.visit_stmt(stmt);
            match stmt {
                py::Stmt::Import(one) => {
                    let named = one.names.iter().map(|a| (a.asname.as_ref().unwrap_or(&a.name), &a.name));
                    found.modules.extend(named.map(|(bound, name)| (bound.to_string(), name.to_string())));
                }
                py::Stmt::ImportFrom(one) => found.from(one),
                py::Stmt::FunctionDef(one) => found.defined.extend([one.name.to_string()]),
                py::Stmt::ClassDef(one) => found.defined.extend([one.name.to_string()]),
                _ => {}
            }
        }
        found
    }

    fn from(&mut self, one: &py::StmtImportFrom) {
        let Some(module) = one.module.as_ref().filter(|_| one.level == 0) else { return };
        for part in &one.names {
            let bound = part.asname.as_ref().unwrap_or(&part.name).to_string();
            self.parts.insert(bound, (module.to_string(), part.name.to_string()));
        }
    }

    pub(crate) fn is_defined(&self, name: &str) -> bool {
        self.defined.contains(name) || self.parts.contains_key(name)
    }

    pub(crate) fn is_bound_once(&self, name: &str) -> bool {
        self.names.bound.contains(name) && !self.names.twice.contains(name)
    }

    pub(crate) fn home(&self, expr: &py::Expr) -> Option<(String, String)> {
        let written = dotted(expr)?;
        let first = written.split('.').next().unwrap_or(&written);
        if self.names.bound.contains(first) {
            return None;
        }
        let rest = |known: &str| written.strip_prefix(known).and_then(|rest| rest.strip_prefix('.'));
        let of_module = self.modules.iter().find_map(|(bound, module)| Some((module, rest(bound)?)));
        if let Some((module, name)) = of_module {
            return Some((module.clone(), name.to_owned()));
        }
        let (module, name) = self.parts.get(first)?;
        Some((module.clone(), format!("{name}{}", &written[first.len()..])))
    }

    fn meant(&self, expr: &py::Expr, is_inside: bool) -> Option<(String, String)> {
        let names = if is_inside { &self.names.bound } else { &self.names.outside };
        let is_hidden = |name: &str| names.contains(name);
        let (module, name) = match expr {
            py::Expr::Name(name) => {
                let (module, part) = self.parts.get(name.id.as_str())?;
                if *part == name.id.as_str() || is_hidden(name.id.as_str()) {
                    return None;
                }
                (module.clone(), part.clone())
            }
            py::Expr::Attribute(e) => {
                let written = dotted(&e.value)?;
                if is_hidden(written.split('.').next()?) {
                    return None;
                }
                (self.modules.get(&written)?.clone(), e.attr.to_string())
            }
            _ => return None,
        };
        let is_form = is_language(&module) || FORMS.contains(&&*name);
        (is_form || self.in_bases).then_some((module, name))
    }

    pub(crate) fn own_name(&mut self, expr: &py::Expr, (span, is_inside): (Span, bool)) -> Option<Name> {
        let meant = self.meant(expr, is_inside)?;
        let (module, name) = &meant;
        let is_same = self.parts.get(name).is_some_and(|known| *known == meant);
        let is_taken = self.parts.contains_key(name)
            || self.names.bound.contains(name)
            || self.names.read.contains(name);
        let bound = if is_same || !is_taken { name.clone() } else { format!("{module}.{name}") };
        let bound = Name::from(bound);
        if !is_same {
            self.added.entry(meant).or_insert_with(|| (bound.clone(), span));
        }
        Some(bound)
    }

    pub(crate) fn place(&mut self, body: &mut Vec<Stmt>) {
        let made = |((module, name), (bound, span)): ((String, String), (Name, Span))| {
            let one = ImportName { name: name.into(), bound: Some(bound), span };
            Stmt {
                kind: StmtKind::Import(Import { from: Some(module.into()), level: 0, names: vec![one] }),
                span,
            }
        };
        let is_import = |stmt: &Stmt| matches!(stmt.kind, StmtKind::Import(_));
        let first = body.iter().position(is_import).unwrap_or(0);
        let at = first + body[first..].iter().take_while(|stmt| is_import(stmt)).count();
        body.splice(at..at, std::mem::take(&mut self.added).into_iter().map(made));
    }
}
