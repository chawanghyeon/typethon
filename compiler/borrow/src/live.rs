use std::collections::BTreeSet;

use mir::types::syntax::diagnostics::{large, small};
use mir::types::{Classes, Hold, LocalId};
use mir::{Block, BlockId, Body, Effect, End, Place, Root, Turns, of_end, of_step};

pub(crate) type Live = BTreeSet<LocalId>;

pub(crate) struct Lives<'a> {
    body: &'a Body,
    classes: &'a Classes,
    starts: Vec<Live>,
}

fn used((body, classes): (&Body, &Classes), effect: &Effect, now: &mut Live) {
    if let Effect::Read(Place { root: Root::Local(local), .. })
    | Effect::Move(Place { root: Root::Local(local), .. }) = effect
        && classes.borrows(&body.locals[large(local.0)].kind)
    {
        now.insert(*local);
    }
    if let Effect::Read(place) | Effect::Move(place) = effect
        && let Some(local) = place.whole_local()
        && body.hold(local) == Hold::Own
    {
        now.insert(local);
    }
    let (Effect::Read(place) | Effect::Move(place) | Effect::Fill(place) | Effect::End(place)) = effect;
    if let Root::Local(local) = place.root
        && body.hold(local) == Hold::Ref
        && !place.path.is_empty()
    {
        now.insert(local);
    }
}

impl<'a> Lives<'a> {
    pub(crate) fn new(body: &'a Body, classes: &'a Classes) -> Self {
        let mut lives = Self { body, classes, starts: vec![Live::new(); body.blocks.len()] };
        let mut before = vec![Vec::new(); body.blocks.len()];
        for (at, block) in body.blocks.iter().enumerate() {
            block.next().iter().for_each(|next| before[large(next.0)].push(BlockId(small(at))));
        }
        let mut waiting = Turns::all(body);
        while let Some(at) = waiting.last().map(|at| large(at.0)) {
            let start = lives.start(&body.blocks[at]);
            if start.len() > lives.starts[at].len() {
                lives.starts[at] = start;
                before[at].iter().for_each(|one| waiting.push(*one));
            }
        }
        lives
    }

    pub(crate) fn after_end(&self, block: &Block) -> Live {
        let mut now = Live::new();
        for next in block.next() {
            now.extend(&self.starts[large(next.0)]);
        }
        if let End::Call { into: Some(into), .. } = &block.end
            && let Some(local) = into.whole_local()
        {
            now.remove(&local);
        }
        if matches!(block.end, End::Return) {
            now.extend(self.body.answer);
        }
        now
    }

    pub(crate) fn steps(&self, block: &Block) -> Vec<Live> {
        let mut all = vec![self.after_end(block)];
        let start = self.back(block, &mut |now| all.push(now.clone()));
        all.push(start);
        all.reverse();
        all
    }

    fn start(&self, block: &Block) -> Live {
        self.back(block, &mut |_| {})
    }

    fn back(&self, block: &Block, seen: &mut dyn FnMut(&Live)) -> Live {
        let mut now = self.after_end(block);
        of_end(&block.end, &mut |effect| used((self.body, self.classes), &effect, &mut now));
        for step in block.steps.iter().rev() {
            seen(&now);
            of_step(&step.kind, &mut |effect| {
                if let Effect::Fill(Place { root: Root::Local(local), path }) = &effect
                    && path.is_empty()
                {
                    now.remove(local);
                }
            });
            of_step(&step.kind, &mut |effect| used((self.body, self.classes), &effect, &mut now));
        }
        now
    }
}
