use std::collections::{BTreeMap, BTreeSet};

use diagnostics::APART;
use ruff_python_ast as py;
use ruff_python_ast::visitor::Visitor;
use ruff_text_size::{Ranged, TextRange};

use super::bound::{Bound, Given, imported};
use super::refused::Loads;
use super::{Files, base_of, is_typing_only};
use crate::docs::cleaned;

#[derive(Clone)]
pub(crate) enum Meant {
    Own(String),
    Part(String, String, TextRange),
    Module(String),
    Text(String),
    Nothing,
}

impl Meant {
    pub(super) fn is_same(&self, other: &Self) -> bool {
        match (self, other) {
            (Self::Part(home, name, _), Self::Part(of, other, _)) => (home, name) == (of, other),
            (Self::Module(home), Self::Module(of)) => home == of,
            _ => false,
        }
    }
}

pub(crate) struct Table<'f> {
    files: &'f Files,
    names: Vec<BTreeMap<String, Meant>>,
    given: Vec<BTreeSet<String>>,
    values: BTreeSet<String>,
    moving: BTreeSet<String>,
    containers: BTreeSet<String>,
    first: Vec<BTreeMap<String, u32>>,
    hidden: BTreeSet<String>,
    listed: Vec<Option<Vec<String>>>,
}

type Bodies<'a> = Vec<Vec<&'a py::Stmt>>;

const DEPTH: usize = 16;

fn assigned(stmt: &py::Stmt) -> Option<&str> {
    let target = match stmt {
        py::Stmt::Assign(one) => one.targets.first()?,
        py::Stmt::AnnAssign(one) => &one.target,
        py::Stmt::ClassDef(one) => return Some(&one.name),
        _ => return None,
    };
    target.as_name_expr().map(|name| name.id.as_str())
}

fn listed_in(stmt: &py::Stmt) -> Option<Vec<String>> {
    let (target, value) = match stmt {
        py::Stmt::Assign(one) => (one.targets.first()?, &one.value),
        py::Stmt::AnnAssign(one) => (&*one.target, one.value.as_ref()?),
        _ => return None,
    };
    target.as_name_expr().filter(|name| name.id.as_str() == "__all__")?;
    let items = match &**value {
        py::Expr::List(all) => &all.elts,
        py::Expr::Tuple(all) => &all.elts,
        _ => return None,
    };
    items.iter().map(|one| Some(one.as_string_literal_expr()?.value.to_str().to_owned())).collect()
}

pub(super) fn is_listing(stmt: &py::Stmt) -> bool {
    listed_in(stmt).is_some()
}

fn is_container(stmt: &py::Stmt) -> bool {
    let (annotation, value) = match stmt {
        py::Stmt::Assign(one) => (None, Some(&one.value)),
        py::Stmt::AnnAssign(one) => (Some(&*one.annotation), one.value.as_ref()),
        _ => return false,
    };
    let is_held = |expr: &py::Expr| {
        let of = expr.as_subscript_expr().map_or(expr, |of| &of.value);
        of.as_name_expr().is_some_and(|name| matches!(name.id.as_str(), "list" | "dict" | "set"))
    };
    annotation.is_some_and(is_held)
        || value.is_some_and(|value| match &**value {
            py::Expr::List(_)
            | py::Expr::Dict(_)
            | py::Expr::Set(_)
            | py::Expr::ListComp(_)
            | py::Expr::DictComp(_)
            | py::Expr::SetComp(_) => true,
            py::Expr::Call(call) => is_held(&call.func),
            _ => false,
        })
}

pub(super) fn docs_of(stmt: &py::Stmt) -> Option<String> {
    let text = stmt.as_expr_stmt()?.value.as_string_literal_expr()?;
    Some(text.value.to_str().to_owned())
}

fn is_fixed(stmt: &py::Stmt) -> bool {
    let value = match stmt {
        py::Stmt::Assign(one) => Some(&one.value),
        py::Stmt::AnnAssign(one) => one.value.as_ref(),
        _ => return true,
    };
    value.is_none_or(|value| value.is_literal_expr())
}

fn firsts(body: &[&py::Stmt]) -> BTreeMap<String, u32> {
    let mut found = BTreeMap::new();
    for stmt in body {
        for name in Bound::of(std::iter::once(*stmt)).names {
            found.entry(name).or_insert(stmt.range().start().to_u32());
        }
    }
    found
}

fn hidden(bodies: &Bodies) -> BTreeSet<String> {
    let own = Bound::of(bodies[0].iter().copied()).made;
    let mut found = BTreeSet::new();
    for body in &bodies[1..] {
        let names = Bound::of(body.iter().copied()).names;
        let mut loads = Loads::default();
        body.iter().for_each(|stmt| loads.visit_stmt(stmt));
        found.extend(loads.0.difference(&names).filter(|name| own.contains(*name)).cloned());
    }
    found
}

impl<'f> Table<'f> {
    pub(super) fn of(files: &'f Files, body: &[py::Stmt]) -> Self {
        let mut bodies: Bodies = files.all.iter().map(|_| Vec::new()).collect();
        for stmt in body {
            bodies[files.of(stmt.range().start().to_u32())].push(stmt);
        }
        let given = bodies.iter().map(|body| {
            let mut given = Given::default();
            body.iter().for_each(|stmt| given.visit_stmt(stmt));
            let held: BTreeSet<&str> =
                body.iter().filter(|one| is_container(one)).filter_map(|one| assigned(one)).collect();
            given.added.retain(|name| !held.contains(name.as_str()));
            given.made.union(&given.added).cloned().collect()
        });
        let given: Vec<BTreeSet<String>> = given.collect();
        let listed = bodies.iter().map(|body| body.iter().find_map(|stmt| listed_in(stmt))).collect();
        let first = bodies.iter().map(|body| firsts(body)).collect();
        let (names, values, moving, containers) = Default::default();
        let hidden = hidden(&bodies);
        let mut made = Self { files, names, given, values, moving, containers, first, hidden, listed };
        for (at, body) in bodies.iter().enumerate() {
            let values = body.iter().filter_map(|stmt| assigned(stmt)).map(|name| made.global(at, name));
            let values: Vec<String> = values.collect();
            made.values.extend(values);
            let held = body.iter().filter(|one| is_container(one)).filter_map(|one| assigned(one));
            let held: Vec<String> = held.map(|name| made.global(at, name)).collect();
            made.containers.extend(held);
            let moving = body.iter().filter(|stmt| !is_fixed(stmt)).filter_map(|stmt| assigned(stmt));
            let moving: Vec<String> = moving
                .chain(made.given[at].iter().map(String::as_str))
                .map(|name| made.global(at, name))
                .collect();
            made.moving.extend(moving);
            let names = made.bound_in(at, body);
            made.names.push(names);
        }
        made
    }

    pub(super) fn global(&self, file: usize, name: &str) -> String {
        match file {
            0 if self.hidden.contains(name) => format!("__main__{APART}{name}"),
            0 => name.to_owned(),
            _ => format!("{}{APART}{name}", self.files.all[file].name),
        }
    }

    fn is_known(&self, module: &str) -> bool {
        let inside = |file: &super::File| {
            file.name.strip_prefix(module).is_some_and(|rest| rest.is_empty() || rest.starts_with('.'))
        };
        self.files.all.iter().skip(1).any(inside)
    }

    fn file(&self, module: &str) -> Option<usize> {
        self.files.all.iter().position(|file| file.name == module)
    }

    fn bound_in(&self, at: usize, body: &[&py::Stmt]) -> BTreeMap<String, Meant> {
        let mut names = BTreeMap::new();
        let all = Bound::of(body.iter().copied()).names.into_iter().chain(self.given[at].iter().cloned());
        for name in all {
            let own = Meant::Own(self.global(at, &name));
            names.insert(name, own);
        }
        if at > 0 {
            let file = &self.files.all[at];
            let docs = body.first().and_then(|stmt| docs_of(stmt)).map(|text| cleaned(&text));
            names.entry("__doc__".to_owned()).or_insert(docs.map_or(Meant::Nothing, Meant::Text));
            names.insert("__name__".to_owned(), Meant::Text(file.name.clone()));
            names.insert("__file__".to_owned(), Meant::Text(file.whole.clone()));
        }
        body.iter().for_each(|stmt| self.import_read(at, stmt, &mut names));
        names
    }

    fn whole_read(&self, one: &py::Alias, names: &mut BTreeMap<String, Meant>) {
        let bound = imported(one).to_owned();
        if !self.is_known(&one.name) {
            if one.asname.is_none() && one.name.contains('.') {
                names.insert(bound.clone(), Meant::Own(bound));
            }
            return;
        }
        let meant = match one.name.rsplit_once('.') {
            _ if one.asname.is_none() => Meant::Module(bound.clone()),
            Some((of, part)) => Meant::Part(of.to_owned(), part.to_owned(), one.range),
            None => Meant::Module(one.name.to_string()),
        };
        names.insert(bound, meant);
    }

    fn parts_read(&self, base: &str, all: &[py::Alias], names: &mut BTreeMap<String, Meant>) {
        for one in all {
            let part = Meant::Part(base.to_owned(), one.name.to_string(), one.range);
            let bound = match imported(one) {
                "*" => format!("*{:010}", one.range.start().to_u32()),
                bound => bound.to_owned(),
            };
            names.insert(bound, part);
        }
    }

    pub(super) fn import_read(&self, at: usize, stmt: &py::Stmt, names: &mut BTreeMap<String, Meant>) {
        let inside = match stmt {
            py::Stmt::Import(one) => return one.names.iter().for_each(|one| self.whole_read(one, names)),
            py::Stmt::ImportFrom(one) => {
                if let Some(base) = self.is_project(at, stmt) {
                    self.parts_read(&base, &one.names, names);
                }
                return;
            }
            py::Stmt::If(one) if is_typing_only(&one.test) => &one.body,
            py::Stmt::Try(one) => &one.body,
            _ => return,
        };
        inside.iter().for_each(|stmt| self.import_read(at, stmt, names));
    }

    pub(super) fn is_project(&self, at: usize, stmt: &py::Stmt) -> Option<String> {
        let py::Stmt::ImportFrom(one) = stmt else { return None };
        let file = &self.files.all[at];
        base_of(one, (&file.name, file.is_package)).filter(|base| self.is_known(base))
    }

    pub(super) fn is_known_module(&self, module: &str) -> bool {
        self.is_known(module)
    }

    pub(super) fn meant(&self, at: usize, name: &str) -> Option<Meant> {
        let meant = match self.names[at].get(name) {
            Some(meant) => meant.clone(),
            None => self.starred(at, name)?,
        };
        self.settled(meant)
    }

    pub(super) fn settled(&self, mut meant: Meant) -> Option<Meant> {
        for _ in 0..DEPTH {
            let Meant::Part(module, part, _) = &meant else { break };
            meant = self.part(module, part)?;
        }
        Some(meant)
    }

    fn starred(&self, at: usize, name: &str) -> Option<Meant> {
        let stars = self.names[at].range("*".to_owned().."+".to_owned()).rev();
        stars.map(|(_, meant)| meant).find_map(|meant| {
            let Meant::Part(module, _, _) = meant else { return None };
            let is_shown = match &self.listed[self.file(module)?] {
                Some(listed) => listed.iter().any(|one| one == name),
                None => !name.starts_with('_'),
            };
            is_shown.then(|| self.part(module, name)).flatten()
        })
    }

    pub(super) fn part(&self, module: &str, name: &str) -> Option<Meant> {
        let own = self.file(module).and_then(|file| self.meant(file, name));
        own.or_else(|| {
            let inner = format!("{module}.{name}");
            self.is_known(&inner).then_some(Meant::Module(inner))
        })
    }

    pub(super) fn is_value(&self, name: &str) -> bool {
        self.values.contains(name)
    }

    pub(super) fn is_given(&self, module: &str, name: &str) -> bool {
        self.file(module).is_some_and(|file| self.given[file].contains(name))
    }

    pub(super) fn imports(&self) -> impl Iterator<Item = &Meant> {
        self.names.iter().flat_map(BTreeMap::values)
    }

    pub(super) fn first_at(&self, module: &str, name: &str) -> Option<u32> {
        self.first[self.file(module)?].get(name).copied()
    }

    pub(super) fn imports_of(&self, stmt: &py::Stmt) -> BTreeMap<String, Meant> {
        let mut told = BTreeMap::new();
        if !matches!(stmt, py::Stmt::If(_)) {
            self.import_read(self.files.of(stmt.range().start().to_u32()), stmt, &mut told);
        }
        told
    }

    pub(super) fn given_again(&self, body: &[py::Stmt]) -> Vec<(String, TextRange)> {
        let mut found = Vec::new();
        for stmt in body.iter().filter(|stmt| !matches!(stmt, py::Stmt::Try(_))) {
            let at = self.files.of(stmt.range().start().to_u32());
            let Bound { made, added, .. } = Bound::of(std::iter::once(stmt));
            let mut given = Given::default();
            given.visit_stmt(stmt);
            let is_held = |name: &String| match self.meant(at, name) {
                Some(Meant::Own(own)) => self.containers.contains(&own),
                _ => false,
            };
            let added = added.into_iter().chain(given.added).filter(|name| !is_held(name));
            for name in made.into_iter().chain(given.made).chain(added) {
                if matches!(self.names[at].get(&name), Some(Meant::Part(..) | Meant::Module(_))) {
                    found.push((name, stmt.range()));
                }
            }
        }
        found
    }

    pub(super) fn is_moving(&self, name: &str) -> bool {
        self.moving.contains(name)
    }

    pub(super) fn is_type_read(&self, at: usize, expr: &py::Expr) -> bool {
        let is_open = |name: &str| !self.values.contains(&self.global(at, name));
        match expr {
            py::Expr::Subscript(of) => match &*of.value {
                py::Expr::Name(name) => is_open(&name.id),
                py::Expr::Attribute(_) => true,
                _ => false,
            },
            py::Expr::BinOp(one) => {
                one.op == py::Operator::BitOr
                    && (self.is_type_read(at, &one.left) || self.is_type_read(at, &one.right))
            }
            _ => false,
        }
    }
}

impl Table<'_> {
    pub(super) fn keep_own(&self, stmt: &mut py::Stmt) {
        let value = match stmt {
            py::Stmt::Assign(one) => &mut one.value,
            py::Stmt::AnnAssign(one) => match &mut one.value {
                Some(value) => value,
                None => return,
            },
            _ => return,
        };
        let elts = match &mut **value {
            py::Expr::List(all) => &mut all.elts,
            py::Expr::Tuple(all) => &mut all.elts,
            _ => return,
        };
        let is_other = |one: &py::Expr| {
            let name = one.as_string_literal_expr().map(|text| text.value.to_str());
            let meant = name.and_then(|name| self.names[0].get(name));
            matches!(meant, Some(meant @ (Meant::Part(..) | Meant::Module(_))) if self.settled(meant.clone()).is_some())
        };
        elts.retain(|one| !is_other(one));
    }
}
