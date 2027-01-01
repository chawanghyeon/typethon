use std::collections::BTreeSet;

use types::syntax::diagnostics::{large, small};

use crate::{BlockId, Body};

pub struct Turns {
    ranks: Vec<usize>,
    ready: BTreeSet<(usize, BlockId)>,
}

fn ranks(body: &Body) -> Vec<usize> {
    let count = body.blocks.len();
    let (mut ranks, mut seen) = (vec![count; count], vec![false; count]);
    let mut open = vec![(0, body.blocks.first().map_or_else(Vec::new, crate::Block::next))];
    seen.iter_mut().take(1).for_each(|one| *one = true);
    let mut left = count;
    while let Some((at, after)) = open.last_mut() {
        let Some(next) = after.pop().map(|next| large(next.0)) else {
            left -= 1;
            ranks[*at] = left;
            open.pop();
            continue;
        };
        if !std::mem::replace(&mut seen[next], true) {
            open.push((next, body.blocks[next].next()));
        }
    }
    ranks
}

impl Turns {
    pub fn start(body: &Body) -> Self {
        let mut turns = Self { ranks: ranks(body), ready: BTreeSet::new() };
        turns.push(BlockId(0));
        turns
    }

    pub fn all(body: &Body) -> Self {
        let mut turns = Self::start(body);
        (0..body.blocks.len()).for_each(|at| turns.push(BlockId(small(at))));
        turns
    }

    pub fn push(&mut self, at: BlockId) {
        self.ready.insert((self.ranks[large(at.0)], at));
    }

    pub fn first(&mut self) -> Option<BlockId> {
        self.ready.pop_first().map(|(_, at)| at)
    }

    pub fn last(&mut self) -> Option<BlockId> {
        self.ready.pop_last().map(|(_, at)| at)
    }
}
