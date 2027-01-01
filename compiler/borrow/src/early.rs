use std::collections::{BTreeMap, BTreeSet};

use mir::types::syntax::diagnostics::{Code, Diagnostic, Fix, Span, large};
use mir::types::{ClassId, FuncId, Program, natives};
use mir::{
    Assigned, Body, Callee, Effect, End, HELD, Inside, Place, Root, Step, StepKind, Value, after, assigned,
    of_end, of_step,
};

use crate::summary::Summaries;

type Unset = BTreeSet<usize>;

fn filled(kind: &StepKind) -> Option<usize> {
    match kind {
        StepKind::Set(Place { root: Root::Global(at), path }, _) if path.is_empty() => Some(*at),
        _ => None,
    }
}

#[derive(Default)]
struct Own {
    calls: BTreeSet<FuncId>,
    slots: BTreeSet<FuncId>,
    ends: BTreeSet<FuncId>,
    makes: BTreeSet<ClassId>,
    reads: Unset,
}

impl Own {
    fn called(&mut self, callee: Callee, known: &Summaries) {
        match callee {
            Callee::Direct(func) => self.calls.insert(func),
            Callee::Virtual(func) => self.slots.insert(func),
        };
        self.calls.extend(known.resumed(callee, &[natives::STEP, natives::THROW, natives::END]));
    }
}

#[derive(Clone, Default, PartialEq)]
struct State {
    unset: Unset,
    makes: BTreeSet<ClassId>,
}

fn made(step: &Step, body: &Body, program: &Program) -> Option<ClassId> {
    let StepKind::Set(place, value) = &step.kind else { return None };
    let whole = match (place.path.as_slice(), value) {
        (_, Value::Box(class, _)) => return Some(*class),
        (_, Value::Make(_)) => place.clone(),
        ([Inside::Field(_)], _) => Place { root: place.root, path: Vec::new() },
        _ => return None,
    };
    body.kind(&whole, &program.classes, &program.values).class()
}

struct Early<'a> {
    bodies: BTreeMap<FuncId, &'a Body>,
    program: &'a Program,
    known: &'a Summaries<'a>,
    own: BTreeMap<FuncId, Own>,
    spans: BTreeMap<usize, Span>,
    found: BTreeMap<Span, Diagnostic>,
    given: BTreeMap<FuncId, Unset>,
}

impl Early<'_> {
    fn learn(&mut self, id: FuncId) {
        let Some(body) = self.bodies.get(&id).filter(|_| !self.own.contains_key(&id)) else { return };
        let mut own = Own::default();
        let known = assigned(body, &self.program.classes, &self.program.values);
        for (at, block) in body.blocks.iter().enumerate() {
            own.ends.extend(self.enders(body, at, &known).into_iter().map(|(_, func)| func));
            let mut see = |effect: Effect| match effect {
                Effect::Read(Place { root: Root::Global(at), .. })
                | Effect::Move(Place { root: Root::Global(at), .. }) => {
                    own.reads.insert(*at);
                }
                _ => {}
            };
            block.steps.iter().for_each(|step| of_step(&step.kind, &mut see));
            of_end(&block.end, &mut see);
            own.makes.extend(block.steps.iter().filter_map(|step| made(step, body, self.program)));
            if let End::Call { callee, .. } = &block.end {
                own.called(*callee, self.known);
            }
        }
        self.own.insert(id, own);
    }

    fn enders(&self, body: &Body, at: usize, known: &Assigned) -> Vec<(usize, FuncId)> {
        let mut now = known.starts[at].clone();
        let mut found = Vec::new();
        after(&known.paths, &body.blocks[at], &mut now, &mut |now, (effect, step)| {
            if let Effect::End(place) = effect
                && known.paths.state_of(now, place).is_none_or(|state| state & HELD != 0)
            {
                let of = body.kind(place, &self.program.classes, &self.program.values);
                found.extend(self.known.enders(&of).into_iter().map(|func| (step, func)));
            }
        });
        found
    }

    fn reads(&mut self, first: Own, state: &mut State) -> Unset {
        let mut reads = first.reads;
        let (mut slots, mut ends) = (first.slots, first.ends);
        let mut seen = BTreeSet::new();
        let mut waiting: Vec<FuncId> = first.calls.into_iter().collect();
        loop {
            while let Some(at) = waiting.pop() {
                self.learn(at);
                let Some(own) = self.own.get(&at).filter(|_| seen.insert(at)) else { continue };
                reads.extend(&own.reads);
                slots.extend(&own.slots);
                ends.extend(&own.ends);
                state.makes.extend(&own.makes);
                waiting.extend(&own.calls);
            }
            waiting.extend(
                self.behind((&slots, &ends), &state.makes).into_iter().filter(|func| !seen.contains(func)),
            );
            waiting.retain(|func| self.bodies.contains_key(func));
            if waiting.is_empty() {
                return reads;
            }
        }
    }

    fn behind(
        &self,
        (slots, ends): (&BTreeSet<FuncId>, &BTreeSet<FuncId>),
        makes: &BTreeSet<ClassId>,
    ) -> Vec<FuncId> {
        let classes = &self.program.classes;
        let place = |func: &FuncId| {
            classes.0.iter().find_map(|class| class.slots.iter().position(|one| *one == Some(*func)))
        };
        let places: Vec<usize> = slots.iter().filter_map(place).collect();
        let all = makes.iter().flat_map(|made| places.iter().map(|at| classes[*made].slots.get(*at)));
        let ended = makes.iter().filter_map(|made| classes[*made].ends).filter(|end| ends.contains(end));
        all.filter_map(|slot| *slot?).chain(ended).collect()
    }

    fn walk(&mut self, body: &Body) {
        let mut starts: Vec<Option<State>> = vec![None; body.blocks.len()];
        let unset = self.spans.keys().copied().collect();
        starts[0] = Some(State { unset, makes: BTreeSet::new() });
        let mut waiting = vec![0];
        let known = assigned(body, &self.program.classes, &self.program.values);
        while let Some(at) = waiting.pop() {
            let block = &body.blocks[at];
            let enders = self.enders(body, at, &known);
            let mut state = starts[at].clone().unwrap_or_default();
            for (number, step) in block.steps.iter().enumerate() {
                if let Some(class) = made(step, body, self.program) {
                    state.makes.insert(class);
                    self.gives(class, &state.unset);
                }
                let here = enders.iter().filter(|(at, _)| *at == number);
                let first = Own { ends: here.map(|(_, func)| *func).collect(), ..Own::default() };
                self.told(first, &mut state, step.span);
                filled(&step.kind).map(|at| state.unset.remove(&at));
            }
            if let End::Call { callee, .. } = &block.end {
                let mut first = Own::default();
                first.called(*callee, self.known);
                self.told(first, &mut state, block.span);
            }
            for next in block.next() {
                let known = &mut starts[large(next.0)];
                let mut joined = state.clone();
                let before = known.iter();
                before.for_each(|known| {
                    joined.unset.extend(&known.unset);
                    joined.makes.extend(&known.makes);
                });
                if known.as_ref() != Some(&joined) {
                    *known = Some(joined);
                    waiting.push(large(next.0));
                }
            }
        }
    }

    fn gives(&mut self, class: ClassId, unset: &Unset) {
        let slots = self.program.classes[class].slots.iter().flatten();
        for func in slots.filter(|func| self.program.offered.given.contains(func)) {
            self.given.entry(*func).or_default().extend(unset);
        }
    }

    fn too_early(&mut self) -> BTreeSet<FuncId> {
        let all: Unset = self.spans.keys().copied().collect();
        let mut read = Vec::new();
        for func in self.program.offered.given.clone() {
            let first = Own { calls: BTreeSet::from([func]), ..Own::default() };
            let mut state = State::default();
            read.push((func, self.reads(first, &mut state)));
            state.makes.iter().for_each(|class| self.gives(*class, &all));
        }
        let is_early = |(func, reads): &(FuncId, Unset)| {
            self.given.get(func).is_some_and(|unset| !reads.is_disjoint(unset))
        };
        read.into_iter().filter(is_early).map(|(func, _)| func).collect()
    }

    fn told(&mut self, first: Own, state: &mut State, span: Span) {
        if state.unset.is_empty() || first.calls.is_empty() && first.slots.is_empty() && first.ends.is_empty()
        {
            return;
        }
        let is_run =
            first.calls.iter().any(|func| &*self.program.signatures[large(func.0)].name == "<module>");
        let before = state.makes.clone();
        let early = self.reads(first, state);
        for class in state.makes.difference(&before) {
            self.gives(*class, &state.unset);
        }
        let Some(early) = early.intersection(&state.unset).next() else { return };
        let name = &self.program.values[*early].name;
        let built = state.unset.iter().filter(|_| !is_run).find(|at| {
            self.spans.get(at).is_some_and(|whole| {
                whole.file == span.file && whole.start <= span.start && span.end <= whole.end
            })
        });
        let (span, by, does) = match built {
            Some(built) => {
                let built_name = &self.program.values[*built].name;
                let span = self.spans.get(built).copied().unwrap_or(span);
                (span, format!("`{built_name}`"), format!("builds `{built_name}`"))
            }
            None => (span, "this statement".to_owned(), "runs it".to_owned()),
        };
        let text = format!("`{name}` is defined below {by}, but CPython {does} when the module loads");
        let fix = Fix::help(format!("define `{name}` above it"));
        let wrong = Diagnostic::new(Code::ForwardReference, span, text).with(fix);
        self.found.entry(span).or_insert(wrong);
    }
}

pub(crate) fn check(
    bodies: &[Body],
    program: &Program,
    known: &Summaries,
) -> (BTreeSet<FuncId>, Vec<Diagnostic>) {
    let Some(body) = bodies.iter().find(|body| program.starts == Some(body.id)) else {
        return (BTreeSet::new(), Vec::new());
    };
    let steps = body.blocks.iter().flat_map(|block| &block.steps);
    let spans = steps.filter_map(|step| Some((filled(&step.kind)?, step.span))).collect();
    let all = bodies.iter().map(|body| (body.id, body)).collect();
    let (own, found, given) = (BTreeMap::new(), BTreeMap::new(), BTreeMap::new());
    let mut early = Early { bodies: all, program, known, own, spans, found, given };
    early.walk(body);
    let waits = early.too_early();
    (waits, early.found.into_values().collect())
}
