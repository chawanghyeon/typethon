use std::collections::{BTreeSet, HashMap, HashSet};

use mir::types::syntax::diagnostics::{Code, Diagnostic, Fix, Span, large};
use mir::types::{Hold, LocalId, Mode, Program};
use mir::{
    Block, BlockId, Body, Effect, End, Inside, Operand, Place, Root, StepKind, Value, of_end, of_step,
};

use crate::live::{Live, Lives};
use crate::names::shown;
use crate::summary::Summaries;

#[derive(Clone, Default, PartialEq)]
struct Held {
    places: Vec<Place>,
    through: BTreeSet<LocalId>,
}

type State = HashMap<LocalId, Held>;

const DEEPEST: usize = 6;
const MOST: usize = 24;

fn shortened(places: impl Iterator<Item = Place>) -> Vec<Place> {
    let cut = |places: &mut Vec<Place>, long: usize| {
        let mut out: Vec<Place> = Vec::new();
        for mut place in std::mem::take(places) {
            place.path.truncate(long);
            if !out.contains(&place) {
                out.push(place);
            }
        }
        *places = out;
    };
    let mut all = places.collect();
    cut(&mut all, DEEPEST);
    if all.len() > MOST {
        cut(&mut all, 1);
    }
    all
}

struct Loans<'a> {
    body: &'a Body,
    program: &'a Program,
    known: &'a Summaries<'a>,
    found: Vec<Diagnostic>,
}

pub(crate) fn check(body: &Body, program: &Program, known: &Summaries) -> Vec<Diagnostic> {
    let is_holder = |local: &mir::types::Local| local.hold == Hold::Ref;
    let mut loans = Loans { body, program, known, found: Vec::new() };
    let lives = Lives::new(body);
    let mut starts: Vec<Option<State>> = vec![None; body.blocks.len()];
    starts[0] = Some(State::new());
    let mut waiting = vec![BlockId(0)];
    while let Some(at) = waiting.pop().map(|at| large(at.0)) {
        let mut now = starts[at].clone().unwrap_or_default();
        let block = &body.blocks[at];
        if body.locals.iter().any(is_holder) {
            block.steps.iter().for_each(|step| loans.step(&step.kind, &mut now));
            loans.end(block, &mut now);
        }
        for next in block.next() {
            if joined(&mut starts[large(next.0)], &now) {
                waiting.push(next);
            }
        }
    }
    for (block, start) in body.blocks.iter().zip(starts) {
        if let Some(mut now) = start {
            loans.told_block(block, &mut now, &lives);
        }
    }
    loans.found
}

fn joined(start: &mut Option<State>, now: &State) -> bool {
    let Some(known) = start else {
        *start = Some(now.clone());
        return true;
    };
    let mut grew = false;
    for (local, held) in now {
        let own = known.entry(*local).or_default();
        for place in &held.places {
            if !own.places.contains(place) {
                own.places.push(place.clone());
                grew = true;
            }
        }
        for one in &held.through {
            grew |= own.through.insert(*one);
        }
    }
    grew
}

fn overlap(a: &Place, b: &Place) -> bool {
    let differs =
        |(a, b): (&Inside, &Inside)| matches!((a, b), (Inside::Field(a), Inside::Field(b)) if a != b);
    a.root == b.root && !a.path.iter().zip(&b.path).any(differs)
}

fn whole(place: &Place) -> bool {
    place.path.is_empty()
}

impl Loans<'_> {
    fn base(&self, place: &Place, now: &State) -> Held {
        if let Root::Local(local) = place.root
            && place.path.first() == Some(&Inside::Deref)
            && let Some(held) = now.get(&local)
        {
            let rest = &place.path[1..];
            let inside = |of: &Place| Place { root: of.root, path: [&of.path, rest].concat() };
            let mut through = held.through.clone();
            through.insert(local);
            return Held { places: shortened(held.places.iter().map(inside)), through };
        }
        Held { places: vec![place.clone()], through: BTreeSet::new() }
    }

    fn step(&self, kind: &StepKind, now: &mut State) {
        if let StepKind::Set(into, Value::Use(Operand::Refer(place, _))) = kind
            && let Some(local) = into.whole_local()
        {
            now.insert(local, self.base(place, now));
        }
    }

    fn end(&self, block: &Block, now: &mut State) {
        let End::Call { callee, args, into: Some(into), .. } = &block.end else {
            return;
        };
        let Some(local) = into.whole_local().filter(|local| self.body.hold(*local) == Hold::Ref) else {
            return;
        };
        let mut held = Held::default();
        for arg in args {
            if let Operand::Refer(place, _) = arg {
                let base = self.base(place, now);
                held.places.extend(base.places);
                held.through.extend(base.through);
            }
        }
        let lent = self.known.lends(&self.known.called(*callee));
        held.places.extend(lent.into_iter().map(|at| Place { root: Root::Global(at), path: Vec::new() }));
        now.insert(local, held);
    }

    fn told_block(&mut self, block: &Block, now: &mut State, lives: &Lives) {
        let live = lives.steps(block);
        for (at, step) in block.steps.iter().enumerate() {
            let mut effects = Vec::new();
            of_step(&step.kind, &mut |effect| effects.push(effect));
            for effect in effects {
                self.effect(&effect, now, (&live[at + 1], step.span));
            }
            self.step(&step.kind, now);
        }
        let after = lives.after_end(block);
        let mut effects = Vec::new();
        of_end(&block.end, &mut |effect| effects.push(effect));
        for effect in effects {
            if matches!(effect, Effect::Move(_)) {
                self.effect(&effect, now, (&after, block.span));
            }
        }
        if let End::Call { callee, args, .. } = &block.end {
            self.told_args(args, now, (&after, block.span));
            let changes = self.known.changes(&self.known.called(*callee));
            self.told_globals(&changes, args, now, (&after, block.span));
        }
        self.end(block, now);
    }

    fn effect(&mut self, effect: &Effect, now: &State, at: (&Live, Span)) {
        match effect {
            Effect::Fill(place) if !self.is_holder(place) => self.write(place, "change", now, at),
            Effect::Move(place) => self.write(place, "move", now, at),
            Effect::End(place) => {
                let of = self.body.kind(place, &self.program.classes, &self.program.values);
                self.write(place, "change", now, at);
                let changes = self.known.changes(&self.known.enders(&of));
                self.told_globals(&changes, &[], now, at);
            }
            _ => {}
        }
    }

    fn is_holder(&self, place: &Place) -> bool {
        whole(place) && matches!(place.root, Root::Local(local) if self.body.hold(local) == Hold::Ref)
    }

    fn write(&mut self, place: &Place, how: &str, now: &State, (live, span): (&Live, Span)) {
        let base = self.base(place, now);
        let mut holders: Vec<LocalId> =
            live.iter().copied().filter(|one| !base.through.contains(one)).collect();
        holders.sort();
        for holder in holders {
            let Some(held) = now.get(&holder) else { continue };
            let is_it = |one: &Place| base.places.iter().any(|place| overlap(place, one));
            if held.places.iter().any(is_it) {
                return self.conflict(place, how, holder, span);
            }
        }
    }

    fn conflict(&mut self, place: &Place, how: &str, holder: LocalId, span: Span) {
        let name = shown(self.body, self.program, place);
        let by = &self.body.locals[large(holder.0)].name;
        let own = &self.program.signatures[large(self.body.id.0)].name;
        let (text, help) = if Some(holder) == self.body.answer {
            let help = "return a new value, or take the value it is a part of as a parameter";
            (format!("`{own}` lends a part of its own `{name}`, which ends with the call"), help)
        } else if by.is_empty() {
            let help = "gather the changes in a list and make them after the loop, or loop over a copy";
            (format!("cannot {how} `{name}` while looping over it"), help)
        } else {
            let help =
                "finish with it first and read it again after this, or copy what you need of it into a local";
            (format!("cannot {how} `{name}` while `{by}` borrows it"), help)
        };
        self.found.push(Diagnostic::new(Code::BorrowConflict, span, text).with(Fix::help(help)));
    }

    fn told_args(&mut self, args: &[Operand], now: &State, at: (&Live, Span)) {
        for (number, arg) in args.iter().enumerate() {
            let Operand::Refer(place, Mode::Change) = arg else { continue };
            self.write(place, "change", now, at);
            let base = self.base(place, now);
            let others = args.iter().enumerate().filter(|(other, _)| *other != number);
            for (_, other) in others {
                let (Operand::Refer(other, _) | Operand::Peek(other)) = other else { continue };
                let of = self.body.kind(other, &self.program.classes, &self.program.values);
                let also = self.base(other, now);
                let is_same =
                    also.places.iter().any(|one| base.places.iter().any(|place| overlap(place, one)));
                if is_same && self.program.classes.needs_drop(&of) {
                    let name = shown(self.body, self.program, place);
                    let text = format!("`{name}` is passed as inout and also passed again in this call");
                    let help = Fix::help(format!("pass a copy: `copy.deepcopy({name})`"));
                    self.found.push(Diagnostic::new(Code::BorrowConflict, at.1, text).with(help));
                    return;
                }
            }
        }
    }

    fn told_globals(&mut self, changes: &HashSet<usize>, args: &[Operand], now: &State, at: (&Live, Span)) {
        let mut changes: Vec<usize> = changes.iter().copied().collect();
        changes.sort_unstable();
        for changed in changes {
            let place = Place { root: Root::Global(changed), path: Vec::new() };
            let is_it = |held: &Held| held.places.iter().any(|one| overlap(one, &place));
            let is_lent = args.iter().any(|arg| match arg {
                Operand::Refer(one, Mode::Read) => is_it(&self.base(one, now)),
                _ => false,
            });
            if is_lent || at.0.iter().filter_map(|one| now.get(one)).any(is_it) {
                let name = &self.program.values[changed].name;
                let text =
                    format!("this call changes the module-level `{name}` while it is still borrowed here");
                let help = Fix::help(format!("copy what you need of `{name}` before the call"));
                self.found.push(Diagnostic::new(Code::BorrowConflict, at.1, text).with(help));
            }
        }
    }
}
