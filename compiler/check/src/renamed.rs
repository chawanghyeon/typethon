use types::syntax::diagnostics::{Edit, Span};
use types::syntax::{self as ast, ExprId, ExprKind, Exprs, Literal, Stmt, StmtKind};

use crate::ahead::{Step, path_to, within};
use crate::flow::{each_stmt, inner, parts};
use crate::world::{PROGRAM, World};

pub(crate) struct Renamed {
    pub(crate) name: String,
    pub(crate) edits: Vec<Edit>,
}

struct Names<'a> {
    exprs: &'a Exprs,
    name: &'a str,
}

struct Bound<'a> {
    target: Span,
    scope: Vec<&'a [Stmt]>,
    beside: Vec<ExprId>,
    later: Vec<&'a [Stmt]>,
}

fn function(stmt: &Stmt) -> Option<&ast::Function> {
    match &stmt.kind {
        StmtKind::Function(one) => Some(one),
        _ => None,
    }
}

fn is_loop(stmt: &Stmt) -> bool {
    matches!(stmt.kind, StmtKind::For { .. } | StmtKind::While(..))
}

impl<'a> Names<'a> {
    fn is_it(&self, id: ExprId) -> bool {
        self.exprs[id].name().is_some_and(|one| **one == *self.name)
    }

    fn of_expr(&self, id: ExprId, found: &mut Vec<Span>) {
        if self.is_it(id) {
            found.push(self.exprs[id].span);
        }
        if let ExprKind::Lambda(made) = &self.exprs[id].kind {
            found.extend(self.of(&made.body));
        }
        inner(self.exprs, id).into_iter().for_each(|one| self.of_expr(one, found));
    }

    fn of(&self, body: &[Stmt]) -> Vec<Span> {
        let mut found = Vec::new();
        each_stmt(body, &mut |stmt| {
            parts(stmt).into_iter().for_each(|id| self.of_expr(id, &mut found));
            match &stmt.kind {
                StmtKind::Function(one) => found.extend(self.of(&one.body)),
                StmtKind::Match(_, cases) => {
                    cases.iter().filter_map(|case| case.guard).for_each(|id| self.of_expr(id, &mut found));
                }
                _ => {}
            }
        });
        found
    }

    fn of_all(&self, bodies: &[&[Stmt]]) -> Vec<Span> {
        bodies.iter().flat_map(|body| self.of(body)).collect()
    }

    fn of_exprs(&self, ids: &[ExprId]) -> Vec<Span> {
        let mut found = Vec::new();
        ids.iter().for_each(|id| self.of_expr(*id, &mut found));
        found
    }

    fn binds_first(&self, body: &[Stmt]) -> bool {
        let first = body.iter().find(|stmt| !self.of(std::slice::from_ref(stmt)).is_empty());
        match first.map(|stmt| &stmt.kind) {
            Some(StmtKind::Assign(targets, value)) => {
                self.of_exprs(&[*value]).is_empty() && targets.iter().any(|one| self.is_it(*one))
            }
            _ => false,
        }
    }

    fn bound_before_use(&self, body: &[Stmt]) -> bool {
        for stmt in body {
            if self.binds_first(std::slice::from_ref(stmt)) {
                return true;
            }
            let given = match &stmt.kind {
                StmtKind::For { target, .. } => self.of_exprs(&[*target]),
                _ => Vec::new(),
            };
            let blocks = stmt.blocks();
            let held = self.of_all(&blocks);
            let all = self.of(std::slice::from_ref(stmt));
            let is_read = all.iter().any(|one| !given.contains(one) && !held.contains(one));
            let is_ready = match &stmt.kind {
                StmtKind::For { inside, .. } if !given.is_empty() => self.of(&inside.other).is_empty(),
                _ => blocks.iter().all(|block| self.bound_before_use(block)),
            };
            if is_read || !is_ready {
                return false;
            }
        }
        true
    }

    fn carried_around(&self, parent: Option<&Stmt>, moved: &[Span]) -> bool {
        let Some(parent) = parent.filter(|parent| is_loop(parent)) else {
            return false;
        };
        if self.of(std::slice::from_ref(parent)).iter().all(|one| moved.contains(one)) {
            return false;
        }
        match &parent.kind {
            StmtKind::While(test, inside) => {
                !self.of_exprs(&[*test]).is_empty() || !self.binds_first(&inside.body)
            }
            StmtKind::For { target, inside, .. } => {
                self.of_exprs(&[*target]).is_empty() && !self.binds_first(&inside.body)
            }
            _ => false,
        }
    }

    fn bound_at(&self, step: &Step<'a>) -> Option<Bound<'a>> {
        let (stmt, tail) = (step.stmt(), &step.block[step.at + 1..]);
        let only = |id: ExprId| match self.of_exprs(&[id]).as_slice() {
            [one] => Some(*one),
            _ => None,
        };
        let plain = |id: ExprId| Bound {
            target: self.exprs[id].span,
            scope: vec![tail],
            beside: Vec::new(),
            later: Vec::new(),
        };
        match &stmt.kind {
            StmtKind::For { target, inside, .. } => {
                let later = vec![inside.other.as_slice(), tail];
                let is_ready = later.iter().all(|body| self.bound_before_use(body));
                let target = only(*target).filter(|_| is_ready)?;
                Some(Bound { target, scope: vec![&inside.body], beside: Vec::new(), later })
            }
            StmtKind::With { items, body, .. } => {
                let at = items.iter().position(|(_, into)| into.is_some_and(|id| self.is_it(id)))?;
                let beside = items[at + 1..].iter().map(|(of, _)| *of).collect();
                let target = self.exprs[items[at].1?].span;
                Some(Bound { target, scope: vec![body, tail], beside, later: Vec::new() })
            }
            StmtKind::Assign(targets, _) if targets.len() == 1 => {
                let target = only(targets[0])?;
                Some(Bound { target, scope: vec![tail], beside: Vec::new(), later: Vec::new() })
            }
            StmtKind::Annotated { target, .. } | StmtKind::Augmented(target, ..) => {
                self.is_it(*target).then(|| plain(*target))
            }
            _ => None,
        }
    }

    fn leaves_loop(&self, stmt: &Stmt, scope: &[&[Stmt]]) -> bool {
        let StmtKind::While(test, inside) = &stmt.kind else {
            return false;
        };
        let breaks = |bodies: &[&[Stmt]]| {
            let mut found = Vec::new();
            for body in bodies {
                each_stmt(body, &mut |one| {
                    found.extend(matches!(one.kind, StmtKind::Break).then_some(one.span));
                });
            }
            found
        };
        let (all, own) = (breaks(&[&inside.body]), breaks(scope));
        let is_endless = matches!(self.exprs[*test].kind, ExprKind::Literal(Literal::Bool(true)));
        is_endless && !all.is_empty() && all.iter().all(|one| own.contains(one))
    }

    fn reached_from(&self, path: &[Step<'a>], mut bound: Bound<'a>) -> Bound<'a> {
        for (at, step) in path.iter().enumerate().rev().skip(1) {
            let within = &path[at + 1];
            match &step.stmt().kind {
                StmtKind::Try(tried) if leaves_try(tried, within.block) => {
                    bound.scope.push(&tried.other);
                    if at + 2 == path.len() && within.at + 1 == within.block.len() {
                        bound.later.extend(tried.handlers.iter().map(|one| one.body.as_slice()));
                    }
                }
                _ if !is_loop(step.stmt()) => continue,
                _ if !self.leaves_loop(step.stmt(), &bound.scope) => break,
                _ => {}
            }
            bound.scope.push(&step.block[step.at + 1..]);
        }
        bound
    }

    fn read_later(&self, path: &[Step], left: &[Span]) -> bool {
        let is_passed = |(step, within): (&Step, &Step)| {
            let is_sequential = is_loop(step.stmt()) || matches!(step.stmt().kind, StmtKind::Try(_));
            let (whole, beside) = (self.of(std::slice::from_ref(step.stmt())), self.of(within.block));
            is_sequential && left.iter().any(|one| whole.contains(one) && !beside.contains(one))
        };
        path.iter().zip(&path[1..]).any(is_passed)
            || !path[..path.len() - 1].iter().all(|step| self.bound_before_use(&step.block[step.at + 1..]))
    }

    fn held_elsewhere(&self, whole: &[Stmt], scope: &[Span]) -> bool {
        let mut found = false;
        each_stmt(whole, &mut |stmt| {
            let is_named = |names: &[ast::Name]| names.iter().any(|one| **one == *self.name);
            found |= match &stmt.kind {
                StmtKind::Global(names) | StmtKind::Nonlocal(names) => is_named(names),
                StmtKind::Try(tried) => {
                    tried.handlers.iter().any(|one| one.name.as_ref().is_some_and(|n| **n == *self.name))
                }
                StmtKind::Function(one) => {
                    let is_param = one.params.iter().any(|param| *param.name == *self.name);
                    is_param || self.of(&one.body).iter().any(|one| !scope.contains(one))
                }
                _ => false,
            };
            parts(stmt).into_iter().for_each(|id| found |= self.is_late(id, scope));
        });
        found
    }

    fn is_late(&self, id: ExprId, scope: &[Span]) -> bool {
        let own = match &self.exprs[id].kind {
            ExprKind::Lambda(made) => {
                let is_param = made.params.iter().any(|param| *param.name == *self.name);
                is_param || self.of(&made.body).iter().any(|one| !scope.contains(one))
            }
            _ => false,
        };
        own || inner(self.exprs, id).into_iter().any(|one| self.is_late(one, scope))
    }

    fn moved(&self, path: &[Step<'a>], whole: &[Stmt], target: Span) -> Option<Vec<Span>> {
        let last = path.last()?;
        let bound = self.reached_from(path, self.bound_at(last)?);
        let mut moved = self.of_all(&bound.scope);
        moved.extend(self.of_exprs(&bound.beside));
        if bound.target != target || self.held_elsewhere(whole, &moved) {
            return None;
        }
        moved.push(bound.target);
        let mut kept = self.of(std::slice::from_ref(last.stmt()));
        kept.extend(self.of_all(&bound.later));
        let is_left = |one: &Span| one.start > target.start && !moved.contains(one) && !kept.contains(one);
        let left: Vec<Span> = self.of(whole).into_iter().filter(is_left).collect();
        let is_read = !left.is_empty() && self.read_later(path, &left);
        let is_carried = path.iter().any(|step| self.carried_around(step.parent, &moved));
        moved.sort();
        moved.dedup();
        (!is_read && !is_carried).then_some(moved)
    }
}

fn leaves_try(tried: &ast::Try, body: &[Stmt]) -> bool {
    let leaves = |body: &[Stmt]| {
        body.last().is_some_and(|stmt| {
            matches!(
                stmt.kind,
                StmtKind::Return(_) | StmtKind::Raise(..) | StmtKind::Continue | StmtKind::Break
            )
        })
    };
    std::ptr::eq(tried.body.as_slice(), body)
        && tried.last.is_empty()
        && tried.handlers.iter().all(|one| leaves(&one.body))
}

fn written_as(spans: Vec<Span>, name: &str) -> Vec<Edit> {
    spans.into_iter().map(|span| Edit { span, text: name.to_owned() }).collect()
}

impl<'a> World<'a> {
    pub(crate) fn rebound(&self, target: Span, word: &str) -> Option<Renamed> {
        if !target.in_program() {
            return None;
        }
        let module: &'a ast::Module = self.units[PROGRAM].module;
        let name = self.input.sources.text(target);
        let whole = path_to(&module.body, target.start);
        let path = within(&whole);
        let around = function(path.first()?.parent?)?;
        let names = Names { exprs: &module.exprs, name };
        let moved = names.moved(path, &around.body, target)?;
        let base = name.strip_suffix(&format!("_{word}")).unwrap_or(name);
        let made = self.unused_name(&around.body, &format!("{base}_{word}"));
        let edits = written_as(moved, &made);
        Some(Renamed { name: made, edits })
    }

    pub(crate) fn named_in(&self, body: &[Stmt], name: &str, word: &str) -> Option<(String, Vec<Edit>)> {
        let names = Names { exprs: &self.units[PROGRAM].module.exprs, name };
        let moved = names.of(body);
        if names.held_elsewhere(body, &moved) {
            return None;
        }
        let made = self.unused_name(body, &format!("{name}_{word}"));
        let edits = written_as(moved, &made);
        Some((made, edits))
    }

    pub(crate) fn named_after(&self, step: &Step, name: &str) -> Option<(String, Vec<Edit>)> {
        let names = Names { exprs: &self.units[PROGRAM].module.exprs, name };
        let whole = path_to(&self.units[PROGRAM].module.body, step.stmt().span.start);
        let around = function(within(&whole).first()?.parent?)?;
        let tail = &step.block[step.at + 1..];
        let moved = names.of(tail);
        let is_left = |one: &Span| one.start > step.stmt().span.end && !moved.contains(one);
        if names.of(&around.body).iter().any(is_left) || names.held_elsewhere(&around.body, &moved) {
            return None;
        }
        let made = self.unused_name(&around.body, &format!("{name}_new"));
        let edits = written_as(moved, &made);
        Some((made, edits))
    }
}
