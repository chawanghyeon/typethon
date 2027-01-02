mod bound;
mod linked;
mod nodes;
mod quiet;
mod refused;
mod scoped;
mod table;

use std::collections::{BTreeSet, VecDeque};
use std::ops::Range;

use diagnostics::{Part, large, small};
use ruff_python_ast as py;
use ruff_python_ast::visitor::Visitor;
use ruff_text_size::Ranged;

pub(crate) use bound::Every;
pub(crate) use linked::linked;
pub(crate) use scoped::Scoped;
pub(crate) use table::Meant;

pub struct Found {
    pub path: String,
    pub whole: String,
    pub text: String,
    pub is_package: bool,
}

pub(crate) struct File {
    pub(crate) name: String,
    pub(crate) path: String,
    pub(crate) whole: String,
    pub(crate) is_package: bool,
    pub(crate) ranges: Vec<Range<u32>>,
    top: u32,
    pub(crate) is_late: bool,
}

#[derive(Default)]
pub struct Files {
    pub text: String,
    pub parts: Vec<Part>,
    pub(crate) all: Vec<File>,
    known: BTreeSet<String>,
    later: VecDeque<String>,
    is_late: bool,
    pub(crate) above: Option<Vec<String>>,
}

type Find<'a> = &'a dyn Fn(&str) -> Option<Found>;

pub(crate) fn is_typing_only(test: &py::Expr) -> bool {
    match test {
        py::Expr::Name(name) => name.id.as_str() == "TYPE_CHECKING",
        py::Expr::Attribute(of) => of.attr.as_str() == "TYPE_CHECKING",
        _ => false,
    }
}

pub(crate) fn base_of(one: &py::StmtImportFrom, (own, is_package): (&str, bool)) -> Option<String> {
    let module = one.module.as_ref().map_or("", |name| name.as_str());
    if one.level == 0 {
        return Some(module.to_owned());
    }
    let mut parts: Vec<&str> = own.split('.').collect();
    let up = large(one.level) - usize::from(is_package);
    parts.truncate(parts.len().checked_sub(up)?);
    if parts.is_empty() {
        return None;
    }
    parts.extend(Some(module).filter(|name| !name.is_empty()));
    Some(parts.join("."))
}

fn with_packages(name: &str) -> impl Iterator<Item = String> + '_ {
    let ends = name.match_indices('.').map(|(at, _)| at).chain([name.len()]);
    ends.filter(|end| *end > 0).map(|end| name[..end].to_owned())
}

fn is_guard(stmt: &py::Stmt) -> bool {
    let py::Stmt::If(one) = stmt else { return false };
    let left = one.test.as_compare_expr().and_then(|test| test.operands.first()?.as_name_expr());
    left.is_some_and(|name| name.id.as_str() == "__name__")
}

pub(crate) fn is_above(stmt: &py::Stmt) -> bool {
    match stmt {
        py::Stmt::Expr(one) => one.value.is_string_literal_expr(),
        py::Stmt::ImportFrom(one) => one.module.as_deref() == Some("__future__"),
        _ => false,
    }
}

fn end_line(text: &mut String, own: usize) {
    if own > 0 && !text.is_empty() && !text.ends_with('\n') {
        text.push('\n');
    }
}

impl Files {
    pub fn joined(entry: (&str, Found), find: Find, is_program: bool) -> Self {
        let (name, found) = entry;
        let above = (!is_program).then(|| with_packages(name).filter(|one| one != name).collect());
        let mut all = Self { above, ..Self::default() };
        all.known.insert(name.to_owned());
        all.load((name, found), find);
        all
    }

    fn load(&mut self, (name, found): (&str, Found), find: Find) {
        let own = self.all.len();
        let Found { path, whole, mut text, is_package } = found;
        end_line(&mut text, own);
        let parsed = ruff_python_parser::parse_module(&text).ok();
        let body: &[py::Stmt] = parsed.as_ref().map_or(&[], |parsed| &parsed.syntax().body);
        let top = body.iter().find(|stmt| !is_above(stmt)).map_or(0, |stmt| stmt.range().start().to_u32());
        self.all.push(File {
            name: name.to_owned(),
            path,
            whole,
            is_package,
            ranges: Vec::new(),
            top,
            is_late: self.is_late,
        });
        let mut from = 0;
        for stmt in body {
            let start = stmt.range().start().to_usize();
            let start = text[..start].rfind('\n').map_or(0, |at| at + 1).max(from);
            let wanted = self.wanted(stmt, own);
            for name in wanted {
                let Some(found) = self.unread(&name, find) else { continue };
                self.piece(own, &text, from..start);
                from = start;
                self.load((&name, found), find);
            }
            self.wait_for(stmt, own);
            if own == 0 && is_guard(stmt) {
                self.piece(own, &text, from..start);
                from = start;
                self.load_late(find);
            }
        }
        let long = text.len();
        self.piece(own, &text, from..long);
        if own == 0 && !self.later.is_empty() {
            self.load_late(find);
        }
    }

    fn wait_for(&mut self, stmt: &py::Stmt, own: usize) {
        let mut inside = Every::default();
        inside.visit_stmt(stmt);
        for stmt in &inside.0 {
            let wanted = self.wanted(stmt, own);
            self.later.extend(wanted);
        }
    }

    fn load_late(&mut self, find: Find) {
        self.is_late = true;
        while let Some(name) = self.later.pop_front() {
            if let Some(found) = self.unread(&name, find) {
                self.load((&name, found), find);
            }
        }
        self.is_late = false;
    }

    fn unread(&mut self, name: &str, find: Find) -> Option<Found> {
        let is_above = |all: &Vec<String>| all.iter().any(|one| one == name);
        if self.known.contains(name) || self.above.as_ref().is_some_and(is_above) {
            return None;
        }
        let found = find(name)?;
        self.known.insert(name.to_owned());
        Some(found)
    }

    fn piece(&mut self, own: usize, text: &str, range: Range<usize>) {
        if range.is_empty() && own > 0 {
            return;
        }
        let start = small(self.text.len());
        self.text.push_str(&text[range.clone()]);
        let end = small(self.text.len());
        self.all[own].ranges.push(start..end);
        let path = self.all[own].path.clone();
        self.parts.push(Part { path, text: text.to_owned(), start, end, from: small(range.start) });
    }

    fn wanted(&mut self, stmt: &py::Stmt, own: usize) -> Vec<String> {
        match stmt {
            py::Stmt::Import(one) => {
                one.names.iter().flat_map(|one| with_packages(&one.name).collect::<Vec<_>>()).collect()
            }
            py::Stmt::ImportFrom(one) => {
                let file = &self.all[own];
                let Some(base) = base_of(one, (&file.name, file.is_package)) else { return Vec::new() };
                let parts = one.names.iter().map(|one| format!("{base}.{}", one.name));
                with_packages(&base).chain(parts).collect()
            }
            py::Stmt::If(one) if is_typing_only(&one.test) => {
                let inside: Vec<String> = one.body.iter().flat_map(|stmt| self.wanted(stmt, own)).collect();
                self.later.extend(inside);
                Vec::new()
            }
            py::Stmt::Try(one) => one.body.iter().flat_map(|stmt| self.wanted(stmt, own)).collect(),
            _ => Vec::new(),
        }
    }

    pub fn path(&self) -> &str {
        self.all.first().map_or("", |file| file.path.as_str())
    }

    pub fn top(&self, path: &str) -> Option<u32> {
        let top = self.all.iter().find(|file| file.path == path)?.top;
        let part = self.parts.iter().rfind(|part| part.path == path && part.from <= top)?;
        Some(part.start + top - part.from)
    }

    pub(crate) fn of(&self, at: u32) -> usize {
        let is_in = |file: &File| file.ranges.iter().any(|range| range.contains(&at));
        self.all.iter().position(is_in).unwrap_or(0)
    }
}
