use std::collections::BTreeSet;

use mir::types::syntax::diagnostics::{Code, Diagnostic, Fix, Span, large};
use mir::types::{ClassId, Classes, FuncId, HELD, Hold, LocalId, Mode, Program, Type};
use mir::{Body, Callee, End, Inside, Operand, Place, Root, StepKind};

use crate::held::{Held, State, overlap};
use crate::live::Live;
use crate::loans::Loans;
use crate::names::shown;

#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
pub(crate) enum Slot {
    Global(usize),
    Field(ClassId, usize),
    Param(usize),
}

pub(crate) type Handed = (FuncId, usize, Slot);

fn slot(body: &Body, program: &Program, place: &Place) -> Option<Slot> {
    let place = &body.origin(place);
    let is_step = |step: &Inside| matches!(step, Inside::Field(_));
    if let Some(last) = place.path.iter().rposition(is_step)
        && let Inside::Field(at) = place.path[last]
    {
        let of = Place { root: place.root, path: place.path[..last].to_vec() };
        let class = body.kind(&of, &program.classes, &program.values).class()?;
        let is_own = matches!(place.root, Root::Local(local) if body.hold(local) != Hold::Ref);
        return (!is_own).then_some(Slot::Field(class, at));
    }
    match place.root {
        Root::Global(at) => Some(Slot::Global(at)),
        Root::Local(local) if large(local.0) < body.params.len() && body.hold(local) == Hold::Ref => {
            Some(Slot::Param(large(local.0)))
        }
        Root::Local(_) => None,
    }
}

fn is_held(body: &Body, into: &Place) -> bool {
    into.whole_local().is_some_and(|local| &*body.locals[large(local.0)].name == HELD)
}

fn is_plain(of: &Type) -> bool {
    of.is_register() || *of == Type::Str
}

fn called(end: &End, (body, program): (&Body, &Program), has_body: &dyn Fn(FuncId) -> bool) -> Vec<Slot> {
    let End::Call { callee, args, into, .. } = end else {
        return Vec::new();
    };
    let (Callee::Direct(func) | Callee::Virtual(func)) = *callee;
    let is_spot = &*program.signatures[large(func.0)].name == "raw_spot"
        && program.signatures[large(body.id.0)].span.file == 0;
    let given = args.iter().filter(|_| !has_body(func)).filter_map(|arg| match arg {
        Operand::Refer(place, Mode::Change) => Some(place),
        _ => None,
    });
    let is_new = |place: &&Place| is_spot || is_plain(&body.kind(place, &program.classes, &program.values));
    let into = into.iter().filter(|into| !is_held(body, into));
    into.chain(given.filter(is_new)).filter_map(|place| slot(body, program, place)).collect()
}

pub(crate) fn slots(body: &Body, program: &Program, has_body: &dyn Fn(FuncId) -> bool) -> BTreeSet<Slot> {
    let mut found = BTreeSet::new();
    for block in &body.blocks {
        for step in &block.steps {
            if let StepKind::Set(into, _) = &step.kind
                && !is_held(body, into)
            {
                found.extend(slot(body, program, into));
            }
        }
        found.extend(called(&block.end, (body, program), has_body));
    }
    found
}

pub(crate) fn handed(body: &Body, program: &Program) -> Vec<Handed> {
    let mut found = Vec::new();
    for block in &body.blocks {
        let End::Call { callee, args, .. } = &block.end else { continue };
        let (Callee::Direct(func) | Callee::Virtual(func)) = *callee;
        for (number, arg) in args.iter().enumerate() {
            if let Operand::Refer(place, Mode::Change) = arg
                && let Some(slot) = slot(body, program, place)
            {
                found.push((func, number, slot));
            }
        }
    }
    found
}

pub(crate) fn is_same_class(classes: &Classes, one: ClassId, other: ClassId) -> bool {
    classes.is_below(one, other) || classes.is_below(other, one)
}

impl Loans<'_> {
    pub(crate) fn is_waiting(&self, local: LocalId) -> bool {
        &*self.body.locals[large(local.0)].name == HELD
    }

    pub(crate) fn told_replaced(
        &mut self,
        called: &[FuncId],
        args: &[Operand],
        now: &State,
        at: (&Live, Span),
    ) {
        let given = self.known.given_new(called);
        let holders = at.0.iter().filter(|local| self.is_waiting(**local));
        let places: Vec<Place> =
            holders.filter_map(|local| now.get(local)).flat_map(|held| held.places.clone()).collect();
        for place in places {
            let is_param = |(number, arg): (usize, &Operand)| match arg {
                Operand::Refer(other, Mode::Change) if given.contains(&Slot::Param(number)) => {
                    self.is_around(other, &place, now)
                }
                Operand::Refer(_, Mode::Change) | Operand::Constant(_) => false,
                Operand::Refer(other, _)
                | Operand::Copy(other)
                | Operand::Move(other)
                | Operand::Peek(other) => self.is_carried(other, &place, now),
            };
            let is_it = self.is_given(&given, &place) || args.iter().enumerate().any(is_param);
            if is_it {
                return self.told_other(&place, at.1);
            }
        }
    }

    pub(crate) fn told_filled(&mut self, into: &Place, now: &State, at: (&Live, Span)) {
        let base = self.base(into, now);
        let holders = at.0.iter().filter(|local| self.is_waiting(**local) && !base.through.contains(local));
        let mut places = holders.filter_map(|local| now.get(local)).flat_map(|held| held.places.iter());
        let is_it = |place: &&Place| base.places.iter().any(|of| starts(place, of));
        if let Some(place) = places.find(is_it).cloned() {
            self.told_other(&place, at.1);
        }
    }

    pub(crate) fn told_ended(&mut self, into: &Place, now: &State, span: Span) {
        let is_own = |place: &&Place| match place.root {
            Root::Local(local) => self.body.hold(local) == Hold::Own,
            Root::Global(_) => false,
        };
        let answer = into.whole_local().filter(|local| self.body.answer == Some(*local));
        let held = answer.and_then(|answer| now.get(&answer));
        let Some(place) = held.and_then(|held| held.places.iter().find(is_own)) else {
            return;
        };
        let own = &self.program.signatures[large(self.body.id.0)].name;
        let whole = Place { root: place.root, path: Vec::new() };
        let name = shown(self.body, self.program, &whole);
        let part =
            if name.is_empty() { "a value it makes".into() } else { format!("a part of its own `{name}`") };
        let text = format!("`{own}` lends {part}, which ends with the call");
        let help =
            "return a value of its own: leave out `borrow[...]`, and copy a part with `copy.deepcopy(...)`";
        self.found.push(Diagnostic::new(Code::BorrowConflict, span, text).with(Fix::help(help)));
    }

    pub(crate) fn told_globals(
        &mut self,
        changes: &BTreeSet<usize>,
        args: &[Operand],
        now: &State,
        at: (&Live, Span),
    ) {
        let mut changes: Vec<usize> = changes.iter().copied().collect();
        changes.sort_unstable();
        for changed in changes {
            let place = Place { root: Root::Global(changed), path: Vec::new() };
            let is_it = |held: &Held| held.places.iter().any(|one| overlap(one, &place));
            let is_lent = args.iter().any(|arg| match arg {
                Operand::Refer(one, Mode::Read) => is_it(&self.base(one, now)),
                _ => false,
            });
            let live = at.0.iter().filter(|one| !self.is_waiting(**one));
            if is_lent || live.filter_map(|one| now.get(one)).any(is_it) {
                let name = &self.program.values[changed].name;
                let text =
                    format!("this call changes the module-level `{name}` while it is still borrowed here");
                let help = Fix::help(format!("copy what you need of `{name}` before the call"));
                self.found.push(Diagnostic::new(Code::BorrowConflict, at.1, text).with(help));
            }
        }
    }

    fn is_around(&self, other: &Place, place: &Place, now: &State) -> bool {
        self.base(other, now).places.iter().any(|of| starts(place, of))
    }

    fn is_carried(&self, other: &Place, place: &Place, now: &State) -> bool {
        let held = other.whole_local().and_then(|local| now.get(&local));
        held.is_some_and(|held| held.changed.iter().chain(&held.captured).any(|of| starts(place, of)))
    }

    pub(crate) fn is_given(&self, given: &BTreeSet<Slot>, place: &Place) -> bool {
        let classes = &self.program.classes;
        let is_root = matches!(place.root, Root::Global(at) if given.contains(&Slot::Global(at)));
        is_root
            || place.path.iter().enumerate().any(|(long, step)| {
                let Inside::Field(at) = step else { return false };
                let of = Place { root: place.root, path: place.path[..long].to_vec() };
                let class = self.body.kind(&of, classes, &self.program.values).class();
                class.is_some_and(|class| {
                    given.iter().any(|slot| {
                        matches!(slot, Slot::Field(other, field)
                            if field == at && is_same_class(classes, *other, class))
                    })
                })
            })
    }

    fn told_other(&mut self, place: &Place, span: Span) {
        let name = shown(self.body, self.program, place);
        let text =
            format!("this gives `{name}` another value while this statement still uses the one it holds");
        let help = Fix::help("work out the index, key or value in a local first");
        self.found.push(Diagnostic::new(Code::BorrowConflict, span, text).with(help));
    }
}

fn starts(place: &Place, of: &Place) -> bool {
    let long = |of: &Place| of.path.iter().filter(|step| matches!(step, Inside::Field(_))).count();
    overlap(place, of) && long(of) <= long(place)
}
