use mir::types::syntax::diagnostics::large;
use mir::types::{Classes, Hold};
use mir::{Block, Body, Effect, End, Locals, Place, Root, backward, of_end, of_step};

pub(crate) type Live = Locals;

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
        let starts = backward(body, |at, starts| {
            let block = &body.blocks[at];
            back((body, classes), block, after((body, starts), block), &mut |_| {})
        });
        Self { body, classes, starts }
    }

    pub(crate) fn after_end(&self, block: &Block) -> Live {
        after((self.body, &self.starts), block)
    }

    pub(crate) fn steps(&self, block: &Block) -> Vec<Live> {
        let after = self.after_end(block);
        let mut all = vec![after.clone()];
        let start = back((self.body, self.classes), block, after, &mut |now| all.push(now.clone()));
        all.push(start);
        all.reverse();
        all
    }
}

fn after((body, starts): (&Body, &[Live]), block: &Block) -> Live {
    let mut now = Live::default();
    for next in block.next() {
        now.join(&starts[large(next.0)]);
    }
    if let End::Call { into: Some(into), .. } = &block.end
        && let Some(local) = into.whole_local()
    {
        now.remove(local);
    }
    if matches!(block.end, End::Return) {
        body.answer.iter().for_each(|answer| now.insert(*answer));
    }
    now
}

fn back(of: (&Body, &Classes), block: &Block, mut now: Live, seen: &mut dyn FnMut(&Live)) -> Live {
    of_end(&block.end, &mut |effect| used(of, &effect, &mut now));
    for step in block.steps.iter().rev() {
        seen(&now);
        of_step(&step.kind, &mut |effect| {
            if let Effect::Fill(Place { root: Root::Local(local), path }) = &effect
                && path.is_empty()
            {
                now.remove(*local);
            }
        });
        of_step(&step.kind, &mut |effect| used(of, &effect, &mut now));
    }
    now
}
