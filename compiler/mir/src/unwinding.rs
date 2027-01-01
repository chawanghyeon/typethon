use std::collections::{BTreeMap, BTreeSet};

use types::syntax::diagnostics::{large, small};
use types::{Classes, Value as Global};

use crate::state::{HELD, after};
use crate::{Assigned, Block, BlockId, Body, End, Step, StepKind, assigned};

struct Chains {
    known: Assigned,
    drops: BTreeMap<BlockId, (Vec<Step>, BlockId)>,
    made: BTreeMap<(BlockId, usize, BlockId), BlockId>,
}

pub(crate) fn share(body: &mut Body, classes: &Classes, globals: &[Global]) {
    let mut chains =
        Chains { known: assigned(body, classes, globals), drops: BTreeMap::new(), made: BTreeMap::new() };
    let count = body.blocks.len();
    let landings: BTreeSet<BlockId> = body.blocks.iter().filter_map(|block| failing(&block.end)).collect();
    for at in landings {
        chains.opened(body, at);
    }
    for at in 0..count {
        chains.led(body, at);
    }
    let mut reached: BTreeSet<BlockId> = (0..body.blocks.len())
        .filter(|at| chains.is_reached(*at))
        .flat_map(|at| body.blocks[at].next())
        .collect();
    reached.insert(BlockId(0));
    for at in chains.drops.keys().filter(|at| !reached.contains(at)) {
        body.blocks[large(at.0)].steps.clear();
    }
}

fn failing(end: &End) -> Option<BlockId> {
    match end {
        End::Call { unwind, .. } | End::Yield { unwind, .. } | End::Raise(_, unwind) => Some(*unwind),
        _ => None,
    }
}

fn leading(end: &mut End) -> Option<&mut BlockId> {
    match end {
        End::Call { unwind, .. } | End::Yield { unwind, .. } | End::Raise(_, unwind) => Some(unwind),
        End::Goto(next) => Some(next),
        _ => None,
    }
}

impl Chains {
    fn is_reached(&self, at: usize) -> bool {
        self.known.starts.get(at).is_none_or(|start| at == 0 || start.iter().any(|state| *state != 0))
    }

    fn opened(&mut self, body: &mut Body, at: BlockId) {
        let last = BlockId(small(body.blocks.len()));
        let block = &mut body.blocks[large(at.0)];
        let count = block.steps.iter().take_while(|step| matches!(step.kind, StepKind::Drop(_))).count();
        if count == 0 {
            return;
        }
        let rest = block.steps.split_off(count);
        let end = std::mem::replace(&mut block.end, End::Goto(last));
        let span = block.span;
        self.drops.insert(at, (block.steps.clone(), last));
        body.blocks.push(Block { steps: rest, end, span });
    }

    fn led(&mut self, body: &mut Body, at: usize) {
        let Some(landing) = leading(&mut body.blocks[at].end).map(|next| *next) else {
            return;
        };
        let Some((drops, last)) = self.drops.get(&landing).filter(|_| self.is_reached(at)) else {
            return;
        };
        let mut now = self.known.starts[at].clone();
        after(&self.known.paths, &body.blocks[at], &mut now, &mut |_, _| {});
        let mut next = *last;
        for (number, step) in drops.iter().enumerate().rev() {
            if !self.is_held(&now, &step.kind) {
                continue;
            }
            next = *self.made.entry((landing, number, next)).or_insert_with(|| {
                let block = Block { steps: vec![step.clone()], end: End::Goto(next), span: step.span };
                body.blocks.push(block);
                BlockId(small(body.blocks.len() - 1))
            });
        }
        if let Some(leads) = leading(&mut body.blocks[at].end) {
            *leads = next;
        }
    }

    fn is_held(&self, now: &[u8], kind: &StepKind) -> bool {
        let StepKind::Drop(place) = kind else {
            return true;
        };
        self.known.paths.state_of(now, place).is_none_or(|state| state & HELD != 0)
    }
}
