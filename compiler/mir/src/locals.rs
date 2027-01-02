use types::LocalId;
use types::syntax::diagnostics::{large, small};

use crate::{BlockId, Body, Turns};

const BITS: usize = 64;

#[derive(Clone, Default, PartialEq)]
pub struct Locals(Vec<u64>);

fn place(local: LocalId) -> (usize, u64) {
    let at = large(local.0);
    (at / BITS, 1 << (at % BITS))
}

impl Locals {
    pub fn insert(&mut self, local: LocalId) {
        let (word, bit) = place(local);
        if self.0.len() <= word {
            self.0.resize(word + 1, 0);
        }
        self.0[word] |= bit;
    }

    pub fn remove(&mut self, local: LocalId) {
        let (word, bit) = place(local);
        self.0.iter_mut().skip(word).take(1).for_each(|held| *held &= !bit);
    }

    pub fn contains(&self, local: LocalId) -> bool {
        let (word, bit) = place(local);
        self.0.get(word).is_some_and(|held| held & bit != 0)
    }

    pub fn is_empty(&self) -> bool {
        self.0.iter().all(|held| *held == 0)
    }

    pub fn iter(&self) -> impl Iterator<Item = LocalId> + '_ {
        self.0.iter().enumerate().flat_map(|(word, held)| {
            let some = |left: &u64| *left != 0;
            let rest = std::iter::successors(Some(*held).filter(some), move |left| {
                Some(left & (left - 1)).filter(some)
            });
            rest.map(move |left| LocalId(small(word * BITS) + left.trailing_zeros()))
        })
    }

    pub fn join(&mut self, more: &Self) -> bool {
        if self.0.len() < more.0.len() {
            self.0.resize(more.0.len(), 0);
        }
        let mut grew = false;
        for (own, more) in self.0.iter_mut().zip(&more.0) {
            grew |= more & !*own != 0;
            *own |= more;
        }
        grew
    }
}

pub fn backward(body: &Body, start: impl Fn(usize, &[Locals]) -> Locals) -> Vec<Locals> {
    let mut starts = vec![Locals::default(); body.blocks.len()];
    let mut before = vec![Vec::new(); body.blocks.len()];
    for (at, block) in body.blocks.iter().enumerate() {
        block.next().iter().for_each(|next| before[large(next.0)].push(BlockId(small(at))));
    }
    let mut waiting = Turns::all(body);
    while let Some(at) = waiting.last().map(|at| large(at.0)) {
        let found = start(at, &starts);
        if starts[at].join(&found) {
            before[at].iter().for_each(|one| waiting.push(*one));
        }
    }
    starts
}
