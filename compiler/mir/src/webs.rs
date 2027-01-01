use std::collections::{BTreeMap, BTreeSet};

use types::syntax::diagnostics::{large, small};
use types::{ExprId, Hold, LocalId};

use crate::build::Builder;
use crate::state::{Effect, of_end, of_step};
use crate::{Block, BlockId, Root};

pub(crate) struct Mark {
    pub(crate) local: LocalId,
    pub(crate) expr: ExprId,
    pub(crate) spot: (BlockId, usize),
    pub(crate) gives: bool,
}

pub(crate) type Role = (ExprId, bool);

type Given = BTreeSet<usize>;

pub(crate) struct Webs<'a> {
    marks: &'a [Mark],
    above: Vec<usize>,
    pub(crate) of: BTreeMap<Role, usize>,
    pub(crate) moved: BTreeSet<usize>,
}

impl<'a> Webs<'a> {
    fn new(marks: &'a [Mark]) -> Self {
        let above = (0..marks.len()).collect();
        Self { marks, above, of: BTreeMap::new(), moved: BTreeSet::new() }
    }

    fn top(&self, mut at: usize) -> usize {
        while self.above[at] != at {
            at = self.above[at];
        }
        at
    }

    fn join(&mut self, first: usize, second: usize) {
        let (first, second) = (self.top(first), self.top(second));
        self.above[first.max(second)] = first.min(second);
    }

    fn given(&self, now: &Given, local: LocalId) -> Option<usize> {
        now.iter().copied().find(|at| self.marks[*at].local == local)
    }

    fn meet(&mut self, now: &Given, local: LocalId) {
        if let Some(first) = self.given(now, local) {
            now.iter().filter(|at| self.marks[**at].local == local).for_each(|at| self.join(first, *at));
        }
    }

    fn walk(&self, now: &mut Given, at: BlockId, see: &mut dyn FnMut(&Given, usize)) {
        for (mark, one) in self.marks.iter().enumerate().filter(|(_, one)| one.spot.0 == at) {
            see(now, mark);
            if one.gives {
                now.retain(|known| self.marks[*known].local != one.local);
                now.insert(mark);
            }
        }
    }

    fn starts(&self, blocks: &[Block]) -> Vec<Given> {
        let mut starts = vec![Given::new(); blocks.len()];
        let mut waiting: Vec<BlockId> = (0..blocks.len()).rev().map(|at| BlockId(small(at))).collect();
        while let Some(at) = waiting.pop() {
            let mut now = starts[large(at.0)].clone();
            self.walk(&mut now, at, &mut |_, _| {});
            for next in blocks[large(at.0)].next() {
                let start = &mut starts[large(next.0)];
                let known = start.len();
                start.extend(&now);
                if start.len() > known {
                    waiting.push(next);
                }
            }
        }
        starts
    }

    fn find(&mut self, blocks: &[Block], moves: &[(LocalId, (BlockId, usize))]) {
        let starts = self.starts(blocks);
        let mut seen: Vec<(Given, usize)> = Vec::new();
        for (at, start) in starts.iter().enumerate() {
            self.walk(&mut start.clone(), BlockId(small(at)), &mut |now, mark| {
                seen.push((now.clone(), mark));
            });
        }
        let marks = self.marks;
        let mut first: BTreeMap<Role, usize> = BTreeMap::new();
        for (now, mark) in &seen {
            let one = &marks[*mark];
            let web = if one.gives { Some(*mark) } else { self.given(now, one.local) };
            if !one.gives {
                self.meet(now, one.local);
            }
            if let Some(web) = web {
                let known = *first.entry((one.expr, one.gives)).or_insert(web);
                self.join(known, web);
            }
        }
        let moved: Vec<usize> = moves.iter().filter_map(|one| self.moved_at(&starts, one)).collect();
        self.moved = moved.into_iter().map(|at| self.top(at)).collect();
        self.of = first.into_iter().map(|(expr, at)| (expr, self.top(at))).collect();
    }

    fn moved_at(
        &self,
        starts: &[Given],
        (local, (block, step)): &(LocalId, (BlockId, usize)),
    ) -> Option<usize> {
        let mut before = self.marks.iter().enumerate().filter(|(_, one)| {
            one.gives && one.local == *local && one.spot.0 == *block && one.spot.1 < *step
        });
        before.next_back().map(|(at, _)| at).or_else(|| self.given(&starts[large(block.0)], *local))
    }

    pub(crate) fn all(&self) -> BTreeSet<usize> {
        self.marks.iter().enumerate().filter(|(_, one)| one.gives).map(|(at, _)| self.top(at)).collect()
    }

    pub(crate) fn gives(&self, web: usize) -> impl Iterator<Item = ExprId> {
        let all = self.marks.iter().enumerate();
        all.filter(move |(at, one)| one.gives && self.top(*at) == web).map(|(_, one)| one.expr)
    }

    fn next_use(&self, at: BlockId, after: Option<usize>, local: LocalId) -> Option<bool> {
        let later = self.marks.iter().enumerate().filter(|(number, one)| {
            one.spot.0 == at && one.local == local && after.is_none_or(|after| *number > after)
        });
        later.map(|(_, one)| one.gives).next()
    }

    pub(crate) fn is_replaced_next(&self, blocks: &[Block], read: usize) -> bool {
        let (local, here) = (self.marks[read].local, self.marks[read].spot.0);
        if let Some(gives) = self.next_use(here, Some(read), local) {
            return gives;
        }
        let (mut seen, mut is_replaced) = (BTreeSet::new(), false);
        let mut waiting = blocks[large(here.0)].next();
        while let Some(at) = waiting.pop() {
            if !seen.insert(at) {
                continue;
            }
            match self.next_use(at, None, local) {
                Some(false) => return false,
                Some(true) => is_replaced = true,
                None => waiting.extend(blocks[large(at.0)].next()),
            }
        }
        is_replaced
    }

    pub(crate) fn read_of(&self, expr: ExprId) -> Option<usize> {
        self.marks.iter().position(|one| one.expr == expr && !one.gives)
    }

    pub(crate) fn local(&self, web: usize) -> LocalId {
        self.marks[web].local
    }

    pub(crate) fn of_local(&self, local: LocalId) -> BTreeSet<usize> {
        self.all().into_iter().filter(|web| self.local(*web) == local).collect()
    }

    pub(crate) fn roles(&self, web: usize) -> impl Iterator<Item = Role> {
        self.of.iter().filter(move |(_, of)| **of == web).map(|(role, _)| *role)
    }
}

impl Builder<'_> {
    pub(crate) fn mark_local(&mut self, local: LocalId, expr: ExprId, gives: bool) {
        let steps = self.blocks[large(self.here.0)].steps.len();
        let is_set = gives && self.locals[large(local.0)].hold != Hold::Ref;
        let spot = (self.here, if is_set { steps.saturating_sub(1) } else { steps });
        self.marks.push(Mark { local, expr, spot, gives });
    }

    pub(crate) fn webs(&self) -> Option<Webs<'_>> {
        let given: BTreeSet<LocalId> =
            self.marks.iter().filter(|one| one.gives).map(|one| one.local).collect();
        if given.iter().all(|local| self.is_plain_owner(*local)) {
            return None;
        }
        let mut moves = Vec::new();
        for (at, block) in self.blocks.iter().enumerate() {
            let mut look = |step: usize, effect: Effect| {
                if let Effect::Move(place) = effect
                    && let Root::Local(local) = place.root
                    && given.contains(&local)
                {
                    moves.push((local, (BlockId(small(at)), step)));
                }
            };
            for (step, one) in block.steps.iter().enumerate() {
                of_step(&one.kind, &mut |effect| look(step, effect));
            }
            of_end(&block.end, &mut |effect| look(block.steps.len(), effect));
        }
        let mut webs = Webs::new(&self.marks);
        webs.find(&self.blocks, &moves);
        Some(webs)
    }
}
