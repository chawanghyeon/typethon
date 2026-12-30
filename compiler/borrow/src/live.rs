use std::collections::BTreeSet;

use mir::types::syntax::diagnostics::large;
use mir::types::{Classes, Hold, LocalId};
use mir::{Block, Body, Effect, End, Place, Root, of_end, of_step};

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
        let mut changed = true;
        while changed {
            changed = false;
            for at in (0..body.blocks.len()).rev() {
                let start = lives.steps(&body.blocks[at]).swap_remove(0);
                if start.len() > lives.starts[at].len() {
                    lives.starts[at] = start;
                    changed = true;
                }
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
        let mut now = self.after_end(block);
        let mut all = vec![now.clone()];
        of_end(&block.end, &mut |effect| used((self.body, self.classes), &effect, &mut now));
        for step in block.steps.iter().rev() {
            all.push(now.clone());
            of_step(&step.kind, &mut |effect| {
                if let Effect::Fill(Place { root: Root::Local(local), path }) = &effect
                    && path.is_empty()
                {
                    now.remove(local);
                }
            });
            of_step(&step.kind, &mut |effect| used((self.body, self.classes), &effect, &mut now));
        }
        all.push(now);
        all.reverse();
        all
    }
}
