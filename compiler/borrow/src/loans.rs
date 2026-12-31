use std::collections::BTreeSet;

use mir::types::syntax::diagnostics::{Code, Diagnostic, Fix, Span, large, small};
use mir::types::{FuncId, Hold, LocalId, Mode, Program, Type};
use mir::{
    Block, BlockId, Body, Callee, Effect, End, Inside, Operand, Place, Root, StepKind, Value, of_end,
    of_step, operands,
};

use crate::held::{Held, State, joined, overlap, shortened, whole};
use crate::live::{Live, Lives};
use crate::names::shown;
use crate::summary::Summaries;
use crate::tasks::Tasks;

pub(crate) struct Loans<'a> {
    pub(crate) body: &'a Body,
    pub(crate) program: &'a Program,
    pub(crate) known: &'a Summaries<'a>,
    pub(crate) tasks: &'a Tasks,
    pub(crate) found: Vec<Diagnostic>,
}

pub(crate) fn check(body: &Body, program: &Program, (known, tasks): (&Summaries, &Tasks)) -> Vec<Diagnostic> {
    let points = |local: &mir::types::Local| program.classes.points(&local.kind);
    let borrows = |local: &mir::types::Local| program.classes.borrows(&local.kind);
    let has_loans =
        body.locals.iter().any(|local| local.hold == Hold::Ref || points(local) || borrows(local));
    let mut loans = Loans { body, program, known, tasks, found: Vec::new() };
    let lives = Lives::new(body, &program.classes);
    let mut starts: Vec<Option<State>> = vec![None; body.blocks.len()];
    starts[0] = Some(State::new());
    let mut waiting = vec![BlockId(0)];
    while let Some(at) = waiting.pop().map(|at| large(at.0)) {
        let mut now = starts[at].clone().unwrap_or_default();
        let block = &body.blocks[at];
        if has_loans {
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

impl Loans<'_> {
    pub(crate) fn base(&self, place: &Place, now: &State) -> Held {
        let is_part = place.path.iter().any(|step| matches!(step, Inside::Member(_) | Inside::Open(_)));
        if let Root::Local(local) = place.root
            && place.path.first() == Some(&Inside::Deref)
            && let Some(held) = now.get(&local)
        {
            let rest = &place.path[1..];
            let inside = |of: &Place| Place { root: of.root, path: [&of.path, rest].concat() };
            let mut through = held.through.clone();
            through.insert(local);
            let is_part = held.is_part || is_part;
            let places = shortened(held.places.iter().map(inside));
            return Held { places, through, is_part, ..Held::default() };
        }
        Held { places: vec![place.clone()], is_part, ..Held::default() }
    }

    fn borrows(&self, local: LocalId) -> bool {
        let local = &self.body.locals[large(local.0)];
        local.hold == Hold::Lent || self.program.classes.borrows(&local.kind)
    }

    fn carried(&self, place: &Place, now: &State) -> Held {
        let mut held = self.base(place, now);
        if let Root::Local(local) = place.root
            && self.borrows(local)
            && let Some(more) = now.get(&local)
        {
            held.add(more);
        }
        held
    }

    fn given(&self, arg: &Operand, now: &State) -> Held {
        match arg {
            Operand::Refer(place, _) => self.carried(place, now),
            Operand::Copy(place) | Operand::Move(place) | Operand::Peek(place) => match place.root {
                Root::Local(local) if self.borrows(local) || place.path.is_empty() => {
                    now.get(&local).cloned().unwrap_or_default()
                }
                _ => Held::default(),
            },
            Operand::Constant(_) => Held::default(),
        }
    }

    fn given_to(&self, wanted: &Type, arg: &Operand, now: &State) -> Held {
        let Operand::Refer(place, _) = arg else {
            return self.given(arg, now);
        };
        let classes = &self.program.classes;
        let kinds = (0..=place.path.len()).map(|long| {
            let part = Place { root: place.root, path: place.path[..long].to_vec() };
            self.body.kind(&part, classes, &self.program.values)
        });
        let kinds: Vec<Type> = kinds.collect();
        if kinds.iter().any(|of| classes.lends_from(of, wanted)) {
            return self.given(arg, now);
        }
        match place.root {
            Root::Local(local) if kinds.iter().any(|of| classes.borrows(of)) => {
                now.get(&local).cloned().unwrap_or_default()
            }
            _ => Held::default(),
        }
    }

    fn kept_by(&self, args: &[Operand], now: &mut State) {
        for (number, arg) in args.iter().enumerate() {
            let Operand::Refer(place, Mode::Change) = arg else { continue };
            let Root::Local(into) = self.body.origin(place).root else { continue };
            if !self.borrows(into) {
                continue;
            }
            let of = &self.body.locals[large(into.0)].kind;
            let others = args.iter().enumerate().filter(|(other, _)| *other != number);
            let more: Vec<Held> = others.map(|(_, other)| self.given_to(of, other, now)).collect();
            let own = now.entry(into).or_default();
            more.iter().for_each(|more| own.add(more));
        }
    }

    fn stored(&self, into: &Place, value: &Value, now: &mut State) {
        if let Root::Local(local) = self.body.origin(into).root
            && self.borrows(local)
        {
            let more: Vec<Held> = operands(value).into_iter().map(|of| self.given(of, now)).collect();
            let own = now.entry(local).or_default();
            more.iter().for_each(|more| own.add(more));
        }
    }

    fn step(&self, kind: &StepKind, now: &mut State) {
        if let StepKind::Drop(Place { root: Root::Local(local), path }) = kind
            && path.is_empty()
        {
            now.remove(local);
        }
        let StepKind::Set(into, value) = kind else {
            return;
        };
        let Some(local) = into.whole_local() else {
            return self.stored(into, value, now);
        };
        if let Value::Use(Operand::Refer(place, _)) = value {
            now.insert(local, self.carried(place, now));
            return;
        }
        if self.holds_nothing(local) {
            now.remove(&local);
        } else {
            self.given_whole(local, value, now);
        }
    }

    fn holds_nothing(&self, local: LocalId) -> bool {
        let of = &self.body.locals[large(local.0)].kind;
        self.body.hold(local) == Hold::Own && (of.is_register() || *of == Type::Str)
    }

    fn given_whole(&self, local: LocalId, value: &Value, now: &mut State) {
        let mut held = Held::default();
        for operand in operands(value) {
            held.add(&self.given(operand, now));
            if let (Operand::Refer(place, Mode::Change), Value::Make(_)) = (operand, value) {
                held.captured.extend(self.base(place, now).places);
            }
            if let (Operand::Move(place), true) = (operand, held.closes) {
                place.whole_local().and_then(|local| now.remove(&local));
            }
        }
        if !held.places.is_empty() {
            now.insert(local, held);
        }
    }

    fn end(&self, block: &Block, now: &mut State) {
        let End::Call { callee, args, into, .. } = &block.end else {
            return;
        };
        self.kept_by(args, now);
        let Some(into) = into else { return };
        let (Callee::Direct(func) | Callee::Virtual(func)) = *callee;
        let signature = &self.program.signatures[large(func.0)];
        if let (Some(local), true) = (into.whole_local(), signature.yields) {
            let held = self.iterator((*callee, signature.captured), args, now);
            now.insert(local, held);
            return;
        }
        let is_kept = |local: &LocalId| self.body.hold(*local) == Hold::Ref || self.borrows(*local);
        let Some(local) = into.whole_local().filter(is_kept) else {
            return;
        };
        let mut held = Held::default();
        let of = &self.body.locals[large(local.0)].kind;
        let is_lent = self.body.hold(local) == Hold::Ref;
        for arg in args {
            held.add(&if is_lent { self.given(arg, now) } else { self.given_to(of, arg, now) });
        }
        if !self.program.classes.is_iterator(of) {
            held.closes = false;
        }
        let lent = self.known.lends(&self.known.called(*callee));
        held.places.extend(lent.into_iter().map(|at| Place { root: Root::Global(at), path: Vec::new() }));
        held.is_part = true;
        now.insert(local, held);
    }

    fn iterator(&self, (callee, captured): (Callee, usize), args: &[Operand], now: &State) -> Held {
        let called = self.known.called(callee);
        let mut held = Held { closes: self.known.closes(&called), ..Held::default() };
        let whole = |at| Place { root: Root::Global(at), path: Vec::new() };
        let is_own = |at: &usize| !self.program.values[*at].is_library;
        held.changed.extend(self.known.changes(&called).into_iter().filter(is_own).map(whole));
        held.places.extend(self.known.lends(&called).into_iter().filter(is_own).map(whole));
        for (at, arg) in args.iter().enumerate() {
            let (Operand::Refer(place, _)
            | Operand::Peek(place)
            | Operand::Copy(place)
            | Operand::Move(place)) = arg
            else {
                continue;
            };
            if let Some(more) = place.whole_local().and_then(|local| now.get(&local)) {
                held.places.extend(more.places.iter().cloned());
                held.changed.extend(more.changed.iter().cloned());
                held.closes |= more.closes;
            }
            let of = self.body.kind(place, &self.program.classes, &self.program.values);
            let is_shared = self.program.classes.is_shared(&of);
            let is_moved = matches!(arg, Operand::Move(_));
            if is_moved || (is_shared && at >= captured && !matches!(arg, Operand::Refer(_, Mode::Change))) {
                continue;
            }
            let base = self.base(place, now);
            if matches!(arg, Operand::Refer(_, Mode::Change)) {
                held.changed.extend(base.places.iter().cloned());
            }
            held.places.extend(base.places);
            held.through.extend(base.through);
        }
        held
    }

    fn told_block(&mut self, block: &Block, now: &mut State, lives: &Lives) {
        let live = lives.steps(block);
        for (at, step) in block.steps.iter().enumerate() {
            let mut effects = Vec::new();
            of_step(&step.kind, &mut |effect| effects.push(effect));
            for effect in effects {
                self.effect(&effect, now, (&live[at + 1], step.span));
            }
            if let StepKind::Set(into, value) = &step.kind {
                self.told_made(value, now, (&live[at + 1], step.span));
                self.told_filled(into, now, (&live[at + 1], step.span));
            }
            self.step(&step.kind, now);
            if let StepKind::Set(into, _) = &step.kind {
                self.told_ended(into, now, step.span);
            }
        }
        let after = lives.after_end(block);
        let mut effects = Vec::new();
        of_end(&block.end, &mut |effect| effects.push(effect));
        for effect in effects {
            if matches!(effect, Effect::Move(_) | Effect::Read(_)) {
                self.effect(&effect, now, (&after, block.span));
            }
        }
        if let End::Call { callee, args, .. } = &block.end {
            self.told_call(*callee, args, now, (&after, block.span));
        }
        if let End::Yield { .. } = &block.end {
            self.told_waiting(now, (&after, block.span));
        }
        self.end(block, now);
        if let End::Call { into: Some(into), .. } = &block.end {
            self.told_ended(into, now, block.span);
        }
    }

    fn told_call(&mut self, callee: Callee, args: &[Operand], now: &State, at: (&Live, Span)) {
        self.told_args(args, now, at);
        let called = self.known.called(callee);
        self.told_again(&called, args, now, at);
        let changes = self.known.changes(&called);
        self.told_globals(&changes, args, now, at);
        self.told_replaced(&called, args, now, at);
    }

    fn told_made(&mut self, value: &Value, now: &State, at: (&Live, Span)) {
        for operand in operands(value).into_iter().filter(|_| matches!(value, Value::Make(_))) {
            if let Operand::Refer(place, Mode::Change) = operand {
                self.write(place, "change", now, at);
            }
        }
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
            Effect::Read(place) => self.read(place, now, at),
            Effect::Fill(_) => {}
        }
    }

    fn read(&mut self, place: &Place, now: &State, (live, span): (&Live, Span)) {
        let base = self.base(place, now);
        let is_it = |one: &Place| {
            matches!(one.root, Root::Local(_)) && base.places.iter().any(|place| overlap(place, one))
        };
        let changer = live.iter().filter(|one| !base.through.contains(one)).find(|one| {
            let of = &self.body.locals[large(one.0)].kind;
            self.program.classes.is_iterator(of)
                && now.get(one).is_some_and(|held| held.changed.iter().any(is_it))
        });
        let Some(changer) = changer else { return };
        let name = shown(self.body, self.program, place);
        let by = &self.body.locals[large(changer.0)].name;
        let text = if by.is_empty() {
            format!("cannot use `{name}` while a loop changes its elements")
        } else {
            format!("cannot use `{name}` while iterator `{by}` changes its elements")
        };
        let help = "loop over a list of the keys or positions, and read each item where it changes";
        self.found.push(Diagnostic::new(Code::BorrowConflict, span, text).with(Fix::help(help)));
    }

    fn is_holder(&self, place: &Place) -> bool {
        whole(place) && matches!(place.root, Root::Local(local) if self.body.hold(local) == Hold::Ref)
    }

    fn write(&mut self, place: &Place, how: &str, now: &State, (live, span): (&Live, Span)) {
        let base = self.base(place, now);
        let closing = now.iter().filter(|(_, held)| held.closes).map(|(local, _)| *local);
        let mut holders: Vec<LocalId> = live.iter().copied().chain(closing).collect();
        holders.retain(|one| {
            !base.through.contains(one) && !self.is_waiting(*one) && Some(*one) != self.body.answer
        });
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
        let of = &self.body.locals[large(holder.0)].kind;
        let (text, help) = if let (true, false) = (self.program.classes.is_iterator(of), by.is_empty()) {
            let help = format!("finish with `{by}` first, or give it a copy");
            let text = format!("cannot {how} `{name}` while iterator `{by}` borrows it");
            self.found.push(Diagnostic::new(Code::BorrowConflict, span, text).with(Fix::help(help)));
            return;
        } else if self.program.classes.borrows(of) && !by.is_empty() {
            let help = format!("finish with the list `{by}` first, or fill it with copies");
            let text =
                format!("cannot {how} `{name}` while the list `{by}` still holds items borrowed from it");
            self.found.push(Diagnostic::new(Code::BorrowConflict, span, text).with(Fix::help(help)));
            return;
        } else if self.body.hold(holder) != Hold::Ref
            && !self.program.classes.is_iterator(of)
            && (by.is_empty() || !self.borrows(holder))
        {
            let help = "work out one of the two in a variable first";
            (format!("`{name}` is borrowed by another argument of this call"), help)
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
            self.told_step(place, now, at);
            let base = self.base(place, now);
            let others = args.iter().enumerate().filter(|(other, _)| *other != number);
            for (_, other) in others {
                let (Operand::Refer(other, _) | Operand::Peek(other)) = other else { continue };
                let of = self.body.kind(other, &self.program.classes, &self.program.values);
                let mut also = self.base(other, now);
                let held = other.whole_local().and_then(|local| now.get(&local));
                also.places.extend(held.iter().flat_map(|held| held.places.iter().cloned()));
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

    fn told_step(&mut self, place: &Place, now: &State, (live, span): (&Live, Span)) {
        let Some(held) = place.whole_local().and_then(|local| now.get(&local)) else {
            return;
        };
        let own = place.whole_local();
        let mut others = live.clone();
        others.retain(|one| Some(*one) != own);
        let mut rest = now.clone();
        own.and_then(|own| rest.remove(&own));
        for changed in &held.changed {
            self.write(changed, "change", &rest, (&others, span));
        }
    }

    fn told_again(&mut self, called: &[FuncId], args: &[Operand], now: &State, at: (&Live, Span)) {
        let own = self.body.id;
        let signature = &self.program.signatures[large(own.0)];
        let is_again = |id: &FuncId| *id != own && self.known.reaches(*id, own);
        if signature.captured == 0 || !called.iter().any(is_again) {
            return;
        }
        for (number, mode) in self.body.params.iter().enumerate().take(signature.captured) {
            let local = LocalId(small(number));
            if *mode != Mode::Change || !self.program.classes.needs_drop(&self.body.locals[number].kind) {
                continue;
            }
            let place = Place { root: Root::Local(local), path: vec![Inside::Deref] };
            let is_it = |held: &Held| held.places.iter().any(|one| overlap(one, &place));
            let captures = |id: &FuncId| self.program.signatures[large(id.0)].captured;
            let shared = called.iter().map(captures).min().unwrap_or_default();
            let is_lent = args.iter().skip(shared).any(|arg| match arg {
                Operand::Refer(one, _) => is_it(&self.base(one, now)),
                _ => false,
            });
            let live = at.0.iter().filter(|one| !self.is_waiting(**one));
            if is_lent || live.filter_map(|one| now.get(one)).any(is_it) {
                let (name, by) = (&self.body.locals[number].name, &signature.name);
                let text = format!(
                    "this can run `{by}` again, which changes `{name}` while it is still borrowed here"
                );
                let help = Fix::help(format!("copy what it needs of `{name}` into a local first"));
                self.found.push(Diagnostic::new(Code::BorrowConflict, at.1, text).with(help));
            }
        }
    }

    fn told_globals(&mut self, changes: &BTreeSet<usize>, args: &[Operand], now: &State, at: (&Live, Span)) {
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
}
