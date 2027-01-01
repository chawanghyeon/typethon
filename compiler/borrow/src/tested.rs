use std::collections::{BTreeMap, BTreeSet};

use mir::types::syntax::diagnostics::{Code, Diagnostic, Fix, Span, large};
use mir::types::{ClassId, FuncId, LocalId, Mode, Program, Type, natives};
use mir::{
    Block, Body, Callee, Effect, End, Inside, Operand, Place, Root, StepKind, Turns, Value, of_end, of_step,
};

use crate::names::shown;
use crate::replaced::{Slot, is_same_class};
use crate::summary::Summaries;
use crate::tasks::Tasks;

#[derive(Debug, Clone, PartialEq, Eq, PartialOrd, Ord)]
struct Spot {
    root: Root,
    fields: Vec<usize>,
    is_open: bool,
}

type Told = (BTreeSet<Type>, Vec<(ClassId, usize)>);
type Doubts = BTreeMap<Spot, BTreeSet<Type>>;
type Test = (LocalId, Spot, Vec<Type>);

struct Tested<'a> {
    body: &'a Body,
    program: &'a Program,
    known: &'a Summaries<'a>,
    spots: BTreeMap<Spot, Told>,
    tasks: &'a Tasks,
    found: Vec<Diagnostic>,
}

fn fields(path: &[Inside]) -> Vec<usize> {
    let field = |step: &Inside| match step {
        Inside::Field(at) => Some(*at),
        _ => None,
    };
    path.iter().filter_map(field).collect()
}

fn joined(into: &mut Option<Doubts>, from: &Doubts) -> bool {
    let Some(known) = into else {
        *into = Some(from.clone());
        return true;
    };
    let before = known.clone();
    for (spot, may) in from {
        known.entry(spot.clone()).or_default().extend(may.iter().cloned());
    }
    *known != before
}

pub(crate) fn check(body: &Body, program: &Program, (known, tasks): (&Summaries, &Tasks)) -> Vec<Diagnostic> {
    let mut tested = Tested { body, program, known, spots: BTreeMap::new(), tasks, found: Vec::new() };
    tested.look();
    if tested.spots.is_empty() {
        return Vec::new();
    }
    let mut starts: Vec<Option<Doubts>> = vec![None; body.blocks.len()];
    starts[0] = Some(Doubts::new());
    let mut waiting = Turns::start(body);
    while let Some(at) = waiting.first().map(|at| large(at.0)) {
        let mut now = starts[at].clone().unwrap_or_default();
        let test = tested.block(&body.blocks[at], &mut now, false);
        for (number, next) in body.blocks[at].next().into_iter().enumerate() {
            if joined(&mut starts[large(next.0)], &answered(&now, test.as_ref(), number == 0)) {
                waiting.push(next);
            }
        }
    }
    for (block, start) in body.blocks.iter().zip(starts) {
        if let Some(mut now) = start {
            tested.block(block, &mut now, true);
        }
    }
    tested.found
}

fn answered(now: &Doubts, test: Option<&Test>, is_true: bool) -> Doubts {
    let mut after = now.clone();
    let Some((_, spot, members)) = test else {
        return after;
    };
    if spot.is_open {
        if is_true {
            after.remove(spot);
        }
    } else if let Some(may) = after.get_mut(spot) {
        may.retain(|one| members.contains(one) == is_true);
    }
    after
}

impl Tested<'_> {
    fn look(&mut self) {
        let mut places: Vec<&Place> = Vec::new();
        for block in &self.body.blocks {
            for step in &block.steps {
                of_step(&step.kind, &mut |effect| places.push(place_of(&effect)));
            }
            of_end(&block.end, &mut |effect| places.push(place_of(&effect)));
        }
        for place in places {
            for (spot, _, all) in self.reads(place) {
                let through = self.through(place, spot.fields.len());
                let told = self.spots.entry(spot).or_default();
                told.0.extend(all);
                told.1.extend(through.into_iter().filter(|one| !told.1.contains(one)).collect::<Vec<_>>());
            }
        }
    }

    fn through(&self, place: &Place, count: usize) -> Vec<(ClassId, usize)> {
        let (classes, values) = (&self.program.classes, &self.program.values);
        let field = |(at, step): (usize, &Inside)| {
            let part = Place { root: place.root, path: place.path[..at].to_vec() };
            match step {
                Inside::Field(field) => {
                    Some(self.body.kind(&part, classes, values).class().map(|of| (of, *field)))
                }
                _ => None,
            }
        };
        place.path.iter().enumerate().filter_map(field).take(count).flatten().collect()
    }

    fn reads(&self, place: &Place) -> Vec<(Spot, BTreeSet<Type>, BTreeSet<Type>)> {
        let mut found = Vec::new();
        let classes = &self.program.classes;
        let all = |of: &Type| of.members().iter().cloned().collect();
        for (at, step) in place.path.iter().enumerate() {
            let part = Place { root: place.root, path: place.path[..at].to_vec() };
            let of = || self.body.kind(&part, classes, &self.program.values);
            match step {
                Inside::Member(member) if matches!(of(), Type::Union(_)) => {
                    found.push((spot_of(&part, false), all(member), all(&of())))
                }
                Inside::Open(id) if of().class().is_none_or(|own| !classes.is_below(own, *id)) => {
                    found.push((spot_of(&part, true), BTreeSet::new(), BTreeSet::new()));
                }
                _ => {}
            }
        }
        found
    }

    fn block(&mut self, block: &Block, now: &mut Doubts, tells: bool) -> Option<Test> {
        let mut test = None;
        for step in &block.steps {
            let mut effects = Vec::new();
            of_step(&step.kind, &mut |effect| effects.push(effect));
            for effect in effects {
                self.effect(&effect, now, tells.then_some(step.span));
            }
            match &step.kind {
                StepKind::Set(into, Value::Is(place, members)) => {
                    test = into.whole_local().map(|local| (local, spot_of(place, false), members.clone()));
                }
                StepKind::Set(into, Value::IsClass(place, _)) => {
                    test = into.whole_local().map(|local| (local, spot_of(place, true), Vec::new()));
                }
                _ => {}
            }
        }
        let mut effects = Vec::new();
        of_end(&block.end, &mut |effect| effects.push(effect));
        for effect in effects {
            self.effect(&effect, now, tells.then_some(block.span));
        }
        self.end(&block.end, now, tells.then_some(block.span));
        let End::Branch(Operand::Peek(on) | Operand::Copy(on) | Operand::Move(on), ..) = &block.end else {
            return None;
        };
        test.filter(|(local, ..)| on.whole_local() == Some(*local))
    }

    fn effect(&mut self, effect: &Effect, now: &mut Doubts, tells: Option<Span>) {
        self.told(place_of(effect), now, tells);
        match effect {
            Effect::Fill(place) => {
                let place = &self.body.origin(place);
                now.retain(|spot, _| !is_within(spot, place));
            }
            Effect::End(place) => {
                let of = self.body.kind(place, &self.program.classes, &self.program.values);
                self.after_code(&self.known.enders(&of), now);
            }
            Effect::Read(_) | Effect::Move(_) => {}
        }
    }

    fn end(&mut self, end: &End, now: &mut Doubts, tells: Option<Span>) {
        match end {
            End::Yield { .. } => {
                let (given, changes) = (self.known.all_given(), self.tasks.changed_meanwhile(self.body));
                self.doubt(now, |spot| {
                    let root = Place { root: spot.root, path: Vec::new() };
                    let is_given = matches!(spot.root, Root::Global(_)) || self.is_through(spot, &given);
                    is_given && self.tasks.may_reach((self.body, self.program), &root, changes)
                });
            }
            End::Call { callee, args, into, .. } => {
                if !self.after_exchange(*callee, args, now) {
                    self.after_call((*callee, args), now);
                }
                if let Some(into) = into {
                    self.effect(&Effect::Fill(into), now, tells);
                }
            }
            _ => {}
        }
    }

    fn after_exchange(&self, callee: Callee, args: &[Operand], now: &mut Doubts) -> bool {
        let (Callee::Direct(func) | Callee::Virtual(func)) = callee;
        let [called, own] = [func, self.body.id].map(|id| &self.program.signatures[large(id.0)]);
        if called.span.in_program() || !own.span.in_program() {
            return false;
        }
        let name = &*called.name;
        match (name, args) {
            (natives::SPOT, [Operand::Refer(..)]) => true,
            (natives::EXCHANGED, [Operand::Refer(place, _), _]) => {
                let place = &self.body.origin(place);
                now.retain(|spot, _| !is_within(spot, place));
                true
            }
            (natives::SWAPPED, [one, other]) => {
                let (Some(one), Some(other)) = (self.found_spot(one), self.found_spot(other)) else {
                    return false;
                };
                let known = (now.remove(&one), now.remove(&other));
                now.extend(known.0.map(|may| (other, may)));
                now.extend(known.1.map(|may| (one, may)));
                true
            }
            _ => false,
        }
    }

    fn found_spot(&self, arg: &Operand) -> Option<Spot> {
        let (Operand::Peek(Place { root, .. })
        | Operand::Copy(Place { root, .. })
        | Operand::Move(Place { root, .. })) = arg
        else {
            return None;
        };
        self.body.blocks.iter().find_map(|block| match &block.end {
            End::Call { args, into: Some(into), .. } if into.root == *root => match args.as_slice() {
                [Operand::Refer(place, _)] => Some(spot_of(&self.body.origin(place), false)),
                _ => None,
            },
            _ => None,
        })
    }

    fn after_call(&self, (callee, args): (Callee, &[Operand]), now: &mut Doubts) {
        let called = self.known.called(callee);
        let (given, late) = (self.known.given_new(&called), self.known.late(&called));
        let has_bodies = self.known.has_bodies(&called);
        let is_through = |spot: &Spot| self.is_through(spot, &given);
        let is_new = |number: usize| !has_bodies || !late.is_empty() || given.contains(&Slot::Param(number));
        for (number, place) in given_to_change(args) {
            let (place, is_new) = (&self.body.origin(place), is_new(number));
            self.doubt(now, |spot| is_within(spot, place) && (is_new || is_through(spot)));
        }
        self.after_code(&called, now);
    }

    fn after_code(&self, called: &[FuncId], now: &mut Doubts) {
        let (given, late) = (self.known.given_new(called), self.known.late(called));
        let changed = self.known.may_change(called);
        let is_whole = |at: &usize| late.contains(at) || given.contains(&Slot::Global(*at));
        let whole: BTreeSet<usize> = changed.iter().copied().filter(is_whole).collect();
        self.doubt(now, |spot| match spot.root {
            Root::Global(at) => {
                whole.contains(&at) || (changed.contains(&at) && self.is_through(spot, &given))
            }
            Root::Local(_) => false,
        });
    }

    fn is_through(&self, spot: &Spot, given: &BTreeSet<Slot>) -> bool {
        let is_given = |(own, at): &(ClassId, usize)| {
            given.iter().any(|slot| match slot {
                Slot::Field(of, field) => field == at && is_same_class(&self.program.classes, *of, *own),
                _ => false,
            })
        };
        self.spots.get(spot).is_some_and(|told| told.1.iter().any(is_given))
    }

    fn doubt(&self, now: &mut Doubts, is_changed: impl Fn(&Spot) -> bool) {
        let changed = self.spots.iter().filter(|(spot, _)| is_changed(spot));
        now.extend(changed.map(|(spot, told)| (spot.clone(), told.0.clone())));
    }

    fn told(&mut self, place: &Place, now: &mut Doubts, tells: Option<Span>) {
        let Some(span) = tells.filter(|_| !now.is_empty()) else {
            return;
        };
        for (spot, wanted, _) in self.reads(place) {
            let is_known = now.get(&spot).is_none_or(|may| !spot.is_open && may.is_subset(&wanted));
            if is_known {
                continue;
            }
            now.remove(&spot);
            let long = place.path.iter().scan(0, |seen, step| {
                *seen += usize::from(matches!(step, Inside::Field(_)));
                Some(*seen)
            });
            let long = long.take_while(|seen| *seen <= spot.fields.len()).count();
            let part = Place { root: place.root, path: place.path[..long].to_vec() };
            let name = shown(self.body, self.program, &part);
            let text = format!("`{name}` may hold another value here than when it was tested");
            let help =
                format!("keep what it needs of `{name}` in a local before that, or test it in between");
            let at = self.body.read_at(place, span);
            self.found.push(Diagnostic::new(Code::BorrowConflict, at, text).with(Fix::help(help)));
        }
    }
}

fn given_to_change(args: &[Operand]) -> Vec<(usize, &Place)> {
    let place = |(number, arg)| match arg {
        &Operand::Refer(ref place, Mode::Change) => Some((number, place)),
        _ => None,
    };
    args.iter().enumerate().filter_map(place).collect()
}

fn place_of<'a>(effect: &Effect<'a>) -> &'a Place {
    let (Effect::Read(place) | Effect::Move(place) | Effect::Fill(place) | Effect::End(place)) = effect;
    place
}

fn spot_of(place: &Place, is_open: bool) -> Spot {
    Spot { root: place.root, fields: fields(&place.path), is_open }
}

fn is_within(spot: &Spot, place: &Place) -> bool {
    let inside = fields(&place.path);
    let is_past = match place.path.iter().rev().find(|step| !matches!(step, Inside::Deref | Inside::Lent)) {
        Some(Inside::Member(_)) => !spot.is_open,
        Some(Inside::Open(_)) => true,
        _ => false,
    };
    spot.root == place.root
        && spot.fields.starts_with(&inside)
        && !(is_past && spot.fields.len() == inside.len())
}
