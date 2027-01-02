use std::collections::{BTreeMap, BTreeSet};
use types::LocalId;
use types::syntax::diagnostics::large;
use types::syntax::{ExprId, ExprKind, Exprs, Name, Stmt, StmtKind};

use crate::context::FnCx;
use declare::read::flow::{each_stmt, inner, parts};
use declare::read::given::{captures, names_in};

type Counts = BTreeMap<Name, usize>;

fn count_expr(exprs: &Exprs, id: ExprId, hidden: &BTreeSet<Name>, found: &mut Counts) {
    match &exprs[id].kind {
        ExprKind::Name(name) => {
            if !hidden.contains(name) {
                *found.entry(name.clone()).or_default() += 1;
            }
        }
        ExprKind::Many { over, .. } => {
            let mut own = hidden.clone();
            over.iter().for_each(|one| names_in(exprs, one.target, &mut own));
            let first = over.first().map(|one| one.items);
            for part in inner(exprs, id) {
                count_expr(exprs, part, if Some(part) == first { hidden } else { &own }, found);
            }
        }
        _ => inner(exprs, id).into_iter().for_each(|part| count_expr(exprs, part, hidden, found)),
    }
}

fn counted(exprs: &Exprs, body: &[Stmt], found: &mut Counts) {
    let none = BTreeSet::new();
    each_stmt(body, &mut |stmt| {
        parts(stmt).into_iter().for_each(|id| count_expr(exprs, id, &none, found));
    });
}

fn is_first_given(exprs: &Exprs, stmt: &Stmt, name: &Name) -> bool {
    let StmtKind::Assign(targets, value) = &stmt.kind else {
        return false;
    };
    let mut read = Counts::new();
    count_expr(exprs, *value, &BTreeSet::new(), &mut read);
    let is_it = |id: &ExprId| matches!(&exprs[*id].kind, ExprKind::Name(known) if known == name);
    targets.len() == 1 && targets.iter().all(is_it) && !read.contains_key(name)
}

fn given_first(exprs: &Exprs, body: &[Stmt]) -> BTreeSet<Name> {
    let (mut seen, mut first) = (Counts::new(), BTreeSet::new());
    for stmt in body {
        let mut here = Counts::new();
        counted(exprs, std::slice::from_ref(stmt), &mut here);
        for name in here.into_keys() {
            if !seen.contains_key(&name) && is_first_given(exprs, stmt, &name) {
                first.insert(name.clone());
            }
            seen.insert(name, 1);
        }
    }
    first
}

fn begun(exprs: &Exprs, stmt: &Stmt) -> Vec<BTreeSet<Name>> {
    match &stmt.kind {
        StmtKind::For { target, .. } => {
            let mut found = BTreeSet::new();
            names_in(exprs, *target, &mut found);
            vec![found.clone(), found]
        }
        StmtKind::If { then, other, .. } => vec![given_first(exprs, then), given_first(exprs, other)],
        _ => Vec::new(),
    }
}

fn covered(exprs: &Exprs, body: &[Stmt], active: &BTreeSet<Name>, found: &mut Counts) {
    for stmt in body {
        let begun = begun(exprs, stmt);
        if let StmtKind::For { target, .. } = &stmt.kind {
            let mut inside = Counts::new();
            count_expr(exprs, *target, &BTreeSet::new(), &mut inside);
            for (name, count) in inside.into_iter().filter(|(name, _)| !active.contains(name)) {
                *found.entry(name).or_default() += count;
            }
        }
        for (at, block) in stmt.blocks().into_iter().enumerate() {
            let mut inside = Counts::new();
            let new = begun.get(at).cloned().unwrap_or_default();
            if !new.is_empty() {
                counted(exprs, block, &mut inside);
            }
            for (name, count) in inside {
                if new.contains(&name) && !active.contains(&name) {
                    *found.entry(name).or_default() += count;
                }
            }
            covered(exprs, block, &active.union(&new).cloned().collect(), found);
        }
    }
}

fn given_otherwise(body: &[Stmt]) -> BTreeSet<Name> {
    let mut found = BTreeSet::new();
    each_stmt(body, &mut |stmt| match &stmt.kind {
        StmtKind::Match(_, cases) => {
            cases.iter().for_each(|case| captures(&case.pattern, &mut found));
        }
        StmtKind::Try(tried) => found.extend(tried.handlers.iter().filter_map(|one| one.name.clone())),
        StmtKind::Global(names) | StmtKind::Nonlocal(names) => found.extend(names.iter().cloned()),
        _ => {}
    });
    found
}

pub(crate) fn apart(
    exprs: &Exprs,
    body: &[Stmt],
    shared: &(BTreeSet<Name>, BTreeSet<Name>),
) -> BTreeSet<Name> {
    let (mut all, mut inside) = (Counts::new(), Counts::new());
    covered(exprs, body, &BTreeSet::new(), &mut inside);
    if inside.is_empty() {
        return BTreeSet::new();
    }
    counted(exprs, body, &mut all);
    let other = given_otherwise(body);
    let is_free = |name: &Name| !(shared.0.contains(name) || shared.1.contains(name) || other.contains(name));
    let same = inside.into_iter().filter(|(name, count)| all.get(name) == Some(count) && is_free(name));
    same.map(|(name, _)| name).collect()
}

impl<'a> FnCx<'_, 'a> {
    pub(crate) fn apart_in<R>(&mut self, stmt: &'a Stmt, at: usize, check: impl FnOnce(&mut Self) -> R) -> R {
        let begun = begun(self.exprs, stmt).into_iter().nth(at).unwrap_or_default();
        let new: Vec<Name> = begun
            .into_iter()
            .filter(|name| self.apart.contains(name) && !self.active.contains(name))
            .collect();
        for name in &new {
            self.names.remove(name);
            if let Some(local) = self.past.get(name).copied().filter(|local| self.seen_to_end(*local)) {
                self.names.insert(name.clone(), local);
            }
            self.active.insert(name.clone());
        }
        let made = check(self);
        for name in &new {
            if let Some(local) = self.names.remove(name) {
                self.past.insert(name.clone(), local);
            }
            self.active.remove(name);
        }
        made
    }

    pub(crate) fn seen_to_end(&self, local: LocalId) -> bool {
        let of = self.locals[large(local.0)].kind.clone();
        self.world.classes.reaches(vec![of], |one| {
            let class = one.class().map(|id| &self.world.classes[id]);
            class.is_some_and(|class| {
                class.is_iterator
                    || class.is_holder
                    || class.ends.is_some_and(|ends| self.world.func(ends).scope.in_program())
            })
        })
    }
}
