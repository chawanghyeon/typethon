use std::collections::BTreeSet;

use types::syntax::diagnostics::Span;
use types::syntax::{ExprId, ExprKind, Exprs, Function, Name, Stmt, StmtKind};

use crate::names::globals_of;

pub enum Load<'a> {
    Value(usize),
    Run(&'a Stmt, Vec<usize>),
}

fn names_in(exprs: &Exprs, target: ExprId, found: &mut Vec<(Name, ExprId)>) {
    match &exprs[target].kind {
        ExprKind::Name(name) => found.push((name.clone(), target)),
        ExprKind::Tuple(all) | ExprKind::List(all) => all.iter().for_each(|one| names_in(exprs, *one, found)),
        ExprKind::Star(one) => names_in(exprs, *one, found),
        _ => {}
    }
}

pub(crate) fn names_bound(exprs: &Exprs, stmt: &Stmt, found: &mut Vec<(Name, ExprId)>) {
    match &stmt.kind {
        StmtKind::Assign(targets, _) => targets.iter().for_each(|one| names_in(exprs, *one, found)),
        StmtKind::Annotated { target, .. }
        | StmtKind::Augmented(target, ..)
        | StmtKind::For { target, .. } => names_in(exprs, *target, found),
        StmtKind::With { items, .. } => {
            items.iter().filter_map(|(_, name)| *name).for_each(|one| names_in(exprs, one, found));
        }
        _ => {}
    }
    for block in stmt.blocks() {
        block.iter().for_each(|one| names_bound(exprs, one, found));
    }
}

pub(crate) fn names_changed(exprs: &Exprs, stmt: &Stmt) -> BTreeSet<Name> {
    let mut found = Vec::new();
    names_bound(exprs, stmt, &mut found);
    found.into_iter().map(|(name, _)| name).collect()
}

fn is_whole(stmt: &Stmt) -> bool {
    let is_held = match &stmt.kind {
        StmtKind::Function(_)
        | StmtKind::Class(_)
        | StmtKind::Import(_)
        | StmtKind::Alias { .. }
        | StmtKind::Return(_)
        | StmtKind::Global(_)
        | StmtKind::Nonlocal(_)
        | StmtKind::Other(_) => false,
        StmtKind::For { is_async, .. } | StmtKind::With { is_async, .. } => !is_async,
        _ => true,
    };
    is_held && stmt.blocks().into_iter().flatten().all(is_whole)
}

pub(crate) fn is_run(stmt: &Stmt) -> bool {
    !matches!(
        stmt.kind,
        StmtKind::Annotated { value: None, .. } | StmtKind::Pass | StmtKind::Break | StmtKind::Continue
    ) && is_whole(stmt)
}

struct Cover {
    name: Name,
    within: Span,
    but: Span,
}

pub(crate) struct Scopes {
    stored: BTreeSet<u32>,
    covers: Vec<Cover>,
}

fn holds(within: Span, one: Span) -> bool {
    within.file == one.file && within.start <= one.start && one.end <= within.end
}

impl Scopes {
    pub(crate) fn of(exprs: &Exprs, body: &[Stmt]) -> Self {
        let mut made = Self { stored: BTreeSet::new(), covers: Vec::new() };
        made.read_block(exprs, body, &mut Vec::new());
        for one in exprs.iter() {
            match &one.kind {
                ExprKind::Many { over, .. } => {
                    for inner in over {
                        let but = exprs[over[0].items].span;
                        made.covered(exprs, inner.target, (one.span, but));
                    }
                }
                ExprKind::Lambda(func) => made.takes(func, one.span),
                _ => {}
            }
        }
        made
    }

    fn cover(&mut self, name: Name, within: Span, but: Span) {
        self.covers.push(Cover { name, within, but });
    }

    fn takes(&mut self, func: &Function, span: Span) {
        func.params.iter().for_each(|param| self.cover(param.name.clone(), span, span.at_end()));
    }

    fn covered(&mut self, exprs: &Exprs, target: ExprId, (within, but): (Span, Span)) {
        let mut found = Vec::new();
        names_in(exprs, target, &mut found);
        for (name, id) in found {
            self.stored.insert(exprs[id].span.start);
            self.cover(name, within, but);
        }
    }

    fn read_block(&mut self, exprs: &Exprs, body: &[Stmt], own: &mut Vec<(Name, ExprId)>) {
        for stmt in body {
            let before = own.len();
            match &stmt.kind {
                StmtKind::Assign(targets, _) => targets.iter().for_each(|one| names_in(exprs, *one, own)),
                StmtKind::Annotated { target, .. } => names_in(exprs, *target, own),
                StmtKind::For { target, items, .. } => {
                    names_in(exprs, *target, own);
                    self.covered(exprs, *target, (stmt.span, exprs[*items].span));
                }
                StmtKind::Function(func) => self.read_function(exprs, func, stmt.span),
                StmtKind::Class(class) => self.read_block(exprs, &class.body, &mut Vec::new()),
                _ => {}
            }
            self.stored.extend(own[before..].iter().map(|(_, id)| exprs[*id].span.start));
            stmt.blocks().into_iter().for_each(|block| self.read_block(exprs, block, own));
        }
    }

    fn read_function(&mut self, exprs: &Exprs, func: &Function, span: Span) {
        let (mut own, mut shared) = (Vec::new(), BTreeSet::new());
        self.takes(func, span);
        self.read_block(exprs, &func.body, &mut own);
        globals_of(&func.body, &mut shared);
        own.retain(|(name, _)| !shared.contains(name));
        own.into_iter().for_each(|(name, _)| self.cover(name, span, span.at_end()));
    }

    pub(crate) fn is_read_outside(&self, exprs: &Exprs, name: &Name, stmt: &Stmt) -> bool {
        let covers: Vec<&Cover> = self.covers.iter().filter(|one| one.name == *name).collect();
        let is_covered = |at: Span| covers.iter().any(|one| holds(one.within, at) && !holds(one.but, at));
        exprs.iter().any(|one| {
            let is_named = one.name() == Some(name) && !self.stored.contains(&one.span.start);
            is_named && !holds(stmt.span, one.span) && !is_covered(one.span)
        })
    }
}
