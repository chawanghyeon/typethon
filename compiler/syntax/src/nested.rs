use std::collections::{BTreeMap, BTreeSet};
use std::ops::Range;

use crate::Reader;
use crate::tree::{Class, ExprId, ExprKind, Function, Name, Stmt, StmtKind};

pub(crate) struct Outer {
    name: Name,
    bases: Vec<Name>,
    inner: BTreeSet<Name>,
    whole: Range<usize>,
    inside: Vec<Range<usize>>,
}

#[derive(Default)]
pub(crate) struct Nesting {
    pub(crate) outer: Option<Name>,
    pub(crate) found: Vec<Outer>,
    pub(crate) lifted: Vec<Stmt>,
    pub(crate) hoisted: Vec<Stmt>,
    pub(crate) hidden: usize,
    pub(crate) bodies: Vec<Range<usize>>,
    pub(crate) reads: BTreeMap<u32, Range<usize>>,
}

impl Reader<'_> {
    pub(crate) fn lifted(&mut self, stmt: Stmt, out: &mut Vec<Stmt>) {
        match stmt.kind {
            StmtKind::Class(_) if self.nesting.outer.is_some() => self.nesting.lifted.push(stmt),
            _ if self.is_inside => out.push(stmt),
            _ => self.apart(stmt, out),
        }
    }

    pub(crate) fn note_class(&mut self, class: &Class, first: usize) {
        let inner = self.nesting.lifted.iter().filter_map(|stmt| match &stmt.kind {
            StmtKind::Class(one) => one.name.strip_prefix(&*class.name)?.strip_prefix('.').map(Name::from),
            _ => None,
        });
        let inner: BTreeSet<Name> = inner.filter(|name| !name.contains('.')).collect();
        let bases = class.bases.iter().filter_map(|id| self.exprs[*id].name().cloned()).collect();
        let whole = first..self.exprs.count();
        let inside: Vec<Range<usize>> =
            self.nesting.bodies.iter().filter(|body| body.start >= first).cloned().collect();
        self.nesting.found.push(Outer { name: class.name.clone(), bases, inner, whole, inside });
    }

    pub(crate) fn name_nested(&mut self) {
        let found = std::mem::take(&mut self.nesting.found);
        if found.iter().any(|outer| !outer.inner.is_empty()) {
            self.names_replaced(&found);
        }
        self.nesting.found = found;
    }

    fn names_replaced(&mut self, found: &[Outer]) {
        let known: BTreeMap<&Name, &Outer> = found.iter().map(|outer| (&outer.name, outer)).collect();
        for id in self.exprs.since(0) {
            let made = match &self.exprs[id].kind {
                ExprKind::Attribute(of, name) => self.home_named(found, *of).and_then(|home| {
                    let home = holder(&known, &home, name)?;
                    Some(joined(&home, name))
                }),
                ExprKind::Name(name) => found
                    .iter()
                    .find(|outer| outer.inner.contains(name) && outer.reads(id))
                    .map(|outer| joined(&outer.name, name)),
                _ => None,
            };
            if let Some(name) = made {
                self.exprs.swap(id, ExprKind::Name(name));
            }
        }
    }

    fn home_named(&self, found: &[Outer], of: ExprId) -> Option<Name> {
        let name = self.exprs[of].name()?;
        if !matches!(&**name, "self" | "cls") {
            return Some(name.clone());
        }
        found.iter().find(|outer| outer.whole.contains(&of.at())).map(|outer| outer.name.clone())
    }

    pub(crate) fn body_read(&mut self, made: &mut Function, first: usize) {
        self.nesting.bodies.push(first..self.exprs.count());
        self.nesting.reads.insert(made.signature_end.start, first..self.exprs.count());
        let mut locals: BTreeSet<Name> = made.params.iter().map(|param| param.name.clone()).collect();
        self.bound(&made.body, &mut locals);
        let mut inner = BTreeSet::new();
        let home = Name::from(format!("{}.<locals>", made.name));
        for mut stmt in std::mem::take(&mut made.body) {
            let StmtKind::Class(class) = &mut stmt.kind else {
                made.body.push(stmt);
                continue;
            };
            let place = self.nesting.found.iter().rposition(|one| one.name == class.name);
            let whole = place.map_or(0..0, |at| self.nesting.found[at].whole.clone());
            let is_free = self
                .exprs
                .since(whole.start)
                .take(whole.len())
                .all(|id| self.exprs[id].name().is_none_or(|name| !locals.contains(name)));
            if !is_free {
                made.body.push(stmt);
                continue;
            }
            inner.insert(class.name.clone());
            class.name = joined(&home, &class.name);
            if let Some(at) = place {
                self.nesting.found[at].name = class.name.clone();
            }
            self.nesting.lifted.push(stmt);
        }
        if made.body.is_empty() {
            made.body.push(Stmt { kind: StmtKind::Pass, span: made.signature_end });
        }
        if !inner.is_empty() {
            let whole = first..self.exprs.count();
            self.nesting.found.push(Outer {
                name: home,
                bases: Vec::new(),
                inner,
                whole,
                inside: Vec::new(),
            });
        }
    }

    fn bound(&self, body: &[Stmt], out: &mut BTreeSet<Name>) {
        for stmt in body {
            match &stmt.kind {
                StmtKind::Assign(targets, _) => targets.iter().for_each(|id| self.given_to(*id, out)),
                StmtKind::Annotated { target, .. } | StmtKind::Augmented(target, ..) => {
                    self.given_to(*target, out)
                }
                StmtKind::For { target, .. } => self.given_to(*target, out),
                StmtKind::With { items, .. } => {
                    items.iter().filter_map(|(_, into)| *into).for_each(|id| self.given_to(id, out));
                }
                StmtKind::Function(inner) => drop(out.insert(inner.name.clone())),
                StmtKind::Try(all) => {
                    out.extend(all.handlers.iter().filter_map(|handler| handler.name.clone()));
                }
                _ => {}
            }
            stmt.blocks().into_iter().for_each(|block| self.bound(block, out));
        }
    }

    fn given_to(&self, target: ExprId, out: &mut BTreeSet<Name>) {
        match &self.exprs[target].kind {
            ExprKind::Name(name) => drop(out.insert(name.clone())),
            ExprKind::Tuple(all) | ExprKind::List(all) => all.iter().for_each(|id| self.given_to(*id, out)),
            ExprKind::Star(of) => self.given_to(*of, out),
            _ => {}
        }
    }
}

impl Nesting {
    pub(crate) fn is_class(&self, name: &Name) -> bool {
        self.found.iter().any(|outer| outer.name == *name)
    }
}

impl Outer {
    fn reads(&self, id: ExprId) -> bool {
        self.whole.contains(&id.at()) && !self.inside.iter().any(|body| body.contains(&id.at()))
    }
}

fn joined(home: &Name, name: &Name) -> Name {
    Name::from(format!("{home}.{name}"))
}

fn holder(known: &BTreeMap<&Name, &Outer>, home: &Name, name: &Name) -> Option<Name> {
    let outer = known.get(home)?;
    if outer.inner.contains(name) {
        return Some(home.clone());
    }
    outer.bases.iter().filter(|base| *base != home).find_map(|base| holder(known, base, name))
}
