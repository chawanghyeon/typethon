use std::collections::{BTreeMap, BTreeSet};
use types::syntax::diagnostics::{Span, large};
use types::syntax::{self as ast, ExprKind as Ast, Name};
use types::{ExprId, LocalId, Stmt, StmtKind};

use crate::Checked;
use crate::call::given::given_by;
use crate::context::FnCx;
use crate::stmt::narrow::Known;
use declare::kind::narrow::{Narrowed, Spot, Start};
use declare::read::flow::walk;
use declare::read::given::names_in;

pub(crate) type LostOver = BTreeMap<u32, BTreeSet<(Name, Vec<Name>)>>;

const HEED: &str = "heed_interrupt";
const HEAR: &str = "hear_interrupts";

#[derive(Default)]
pub(crate) struct Turns {
    left: Vec<Narrowed>,
    again: Vec<Narrowed>,
}

pub(crate) struct Turn {
    at: Span,
    before: Narrowed,
    head: Narrowed,
    is_endless: bool,
    test: Option<(ast::ExprId, Narrowed, Known)>,
    pub(crate) leaves: Option<(LocalId, ExprId)>,
}

impl<'a> FnCx<'_, 'a> {
    fn told_spot(&self, spot: &Spot) -> (Name, Vec<Name>) {
        let start = match spot.start {
            Start::Local(local) => self.locals[large(local.0)].name.clone(),
            Start::Global(at) => format!("{at}").into(),
        };
        (start, spot.fields.clone())
    }

    pub(super) fn enters(&mut self, at: Span, target: Option<ast::ExprId>) -> Turn {
        let before = target.map_or_else(|| self.narrowed.clone(), |target| self.without_target(target));
        let mut turn = self.enters_test(at);
        turn.before = before;
        if let Some(target) = target {
            turn.head = self.without_target(target);
        }
        turn
    }

    fn enters_test(&mut self, at: Span) -> Turn {
        let before = self.narrowed.clone();
        if let Some(lost) = self.lost_over.get(&at.start).cloned() {
            let kept = std::mem::take(&mut self.narrowed);
            self.narrowed =
                kept.into_iter().filter(|(spot, _)| !lost.contains(&self.told_spot(spot))).collect();
        }
        Turn { at, before, head: self.narrowed.clone(), is_endless: false, test: None, leaves: None }
    }

    fn without_target(&self, target: ast::ExprId) -> Narrowed {
        let mut names = BTreeSet::new();
        names_in(self.exprs, target, &mut names);
        let locals: Vec<LocalId> = names.iter().filter_map(|name| self.names.get(name)).copied().collect();
        let mut outer = self.narrowed.clone();
        outer.retain(|spot, _| !spot.is_of(&locals));
        outer
    }

    pub(super) fn while_loop(
        &mut self,
        id: ast::ExprId,
        inside: &'a ast::Loop,
        span: Span,
    ) -> Checked<Vec<StmtKind>> {
        let mut turn = self.enters_test(span);
        let test = self.tested(id);
        let (yes, no) = test.as_ref().map(|(_, known)| known.clone()).unwrap_or_default();
        turn.test = Some((id, self.narrowed.clone(), no));
        turn.is_endless = self.is_endless(id);
        self.narrow(&yes);
        let (body, other) = self.looped(inside, turn);
        Ok(vec![StmtKind::While(test?.0, body, other)])
    }

    pub(super) fn ends_turn(&mut self, leaves: bool) -> Vec<StmtKind> {
        let known = self.narrowed.clone();
        if let Some(turns) = self.turns.last_mut().filter(|_| self.reached) {
            if leaves { &mut turns.left } else { &mut turns.again }.push(known);
        }
        if leaves { self.left_loops() } else { vec![StmtKind::Continue] }
    }

    pub(super) fn left_ways(&self) -> [usize; 2] {
        self.turns.last().map_or([0, 0], |turns| [turns.left.len(), turns.again.len()])
    }

    pub(super) fn in_ways(&mut self, [left, again]: [usize; 2], run: impl FnOnce(&mut Self)) {
        let depth = self.guards.len();
        let taken =
            self.turns.last_mut().map(|turns| (turns.left.split_off(left), turns.again.split_off(again)));
        let (left, again) = taken.unwrap_or_default();
        let count = left.len();
        self.guards.extend(left.into_iter().chain(again));
        run(self);
        let mut changed = self.guards.split_off(depth);
        let again = changed.split_off(count);
        if let Some(turns) = self.turns.last_mut() {
            turns.left.extend(changed);
            turns.again.extend(again);
        }
    }

    pub(super) fn last_block(&mut self, last: &'a [ast::Stmt], left: [usize; 2]) -> Vec<Stmt> {
        let always = self.unguard();
        if last.is_empty() {
            return Vec::new();
        }
        let reached = std::mem::replace(&mut self.reached, true);
        self.guard();
        self.narrowed = always;
        let mut made = Vec::new();
        self.in_ways(left, |cx| made = cx.block(last));
        let after = self.unguard();
        let told = std::mem::replace(&mut self.narrowed, after);
        self.narrowed.extend(told);
        self.reached &= reached;
        made
    }

    pub(crate) fn heeds(&mut self, span: Span, is_start: bool) -> Vec<Stmt> {
        let hears = self.world.hears && self.scope.in_program();
        let name = if is_start { HEAR } else { HEED };
        let call = hears.then(|| self.library_called(name, Vec::new(), span).ok()).flatten();
        call.into_iter().map(|call| Stmt { kind: StmtKind::Expr(call), span }).collect()
    }

    pub(crate) fn looped(&mut self, inside: &'a ast::Loop, turn: Turn) -> (Vec<Stmt>, Vec<Stmt>) {
        let leaves = std::mem::replace(&mut self.leaves, turn.leaves);
        self.turns.push(Turns::default());
        self.loops += 1;
        let mut body = self.heeds(turn.at, false);
        body.extend(self.block(&inside.body));
        self.loops -= 1;
        self.leaves = leaves;
        let turns = self.turns.pop().unwrap_or_default();
        self.meets(turns.again);
        self.keeps_over(&turn);
        self.meets(vec![turn.before]);
        if let Some((test, known, no)) = turn.test {
            self.after_test(test);
            self.narrowed.extend(known);
            self.narrow(&no);
        }
        self.reached = !turn.is_endless;
        let other = self.block(&inside.other);
        self.meets(turns.left);
        (body, other)
    }

    fn meets(&mut self, others: Vec<Narrowed>) {
        let end = (self.reached, std::mem::take(&mut self.narrowed));
        self.meet(others.into_iter().map(|known| (true, known)).chain([end]).collect());
    }

    fn after_test(&mut self, test: ast::ExprId) {
        let mut calls = false;
        walk(self.exprs, test, &mut |id| calls |= matches!(self.exprs[id].kind, Ast::Call(_)));
        let names: Vec<Name> = given_by(self.exprs, &[test]).into_iter().collect();
        self.forget(&names);
        if calls {
            self.may_change();
            self.narrowed.retain(|known, _| known.fields.is_empty());
        }
    }

    fn keeps_over(&mut self, turn: &Turn) {
        if !self.reached {
            return;
        }
        let is_lost = |(spot, kind): &(&Spot, &types::Type)| !self.still(spot, kind);
        let lost: Vec<_> = turn.head.iter().filter(is_lost).map(|(spot, _)| self.told_spot(spot)).collect();
        if !lost.is_empty() {
            self.lost_over.entry(turn.at.start).or_default().extend(lost);
            self.learned = true;
        }
    }
}
