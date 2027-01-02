use std::collections::{BTreeMap, BTreeSet};

use mir::types::syntax::diagnostics::large;
use mir::types::{FuncId, Hold, LocalId, Program, Type};
use mir::{Body, Callee, End, Inside, Operand, Place, Root, StepKind, Value, operands};

enum Source<'a> {
    Value(&'a Value),
    Call(FuncId, &'a [Operand]),
}

pub(crate) struct Given<'a> {
    of: BTreeMap<LocalId, Vec<Source<'a>>>,
}

impl<'a> Given<'a> {
    pub(crate) fn new(body: &'a Body) -> Self {
        let mut of: BTreeMap<LocalId, Vec<Source>> = BTreeMap::new();
        for block in &body.blocks {
            for step in &block.steps {
                if let StepKind::Set(into, value) = &step.kind
                    && let Some(local) = into.whole_local()
                {
                    of.entry(local).or_default().push(Source::Value(value));
                }
            }
            if let End::Call { callee: Callee::Direct(func) | Callee::Virtual(func), args, into, .. } =
                &block.end
                && let Some(local) = into.as_ref().and_then(Place::whole_local)
            {
                of.entry(local).or_default().push(Source::Call(*func, args));
            }
        }
        Self { of }
    }
}

pub(crate) struct Traced<'a> {
    body: &'a Body,
    given: &'a Given<'a>,
    program: &'a Program,
    seen: BTreeSet<LocalId>,
    globals: BTreeSet<usize>,
    called: BTreeSet<FuncId>,
}

impl<'a> Traced<'a> {
    pub(crate) fn new(body: &'a Body, given: &'a Given<'a>, program: &'a Program) -> Self {
        let (seen, globals, called) = (BTreeSet::new(), BTreeSet::new(), BTreeSet::new());
        Self { body, given, program, seen, globals, called }
    }

    pub(crate) fn found(self) -> (BTreeSet<usize>, BTreeSet<FuncId>) {
        (self.globals, self.called)
    }

    pub(crate) fn lent(&mut self, operand: &Operand) {
        if let Operand::Refer(place, _) = operand {
            self.follow(place);
        }
    }

    pub(crate) fn follow(&mut self, place: &Place) {
        let is_lent = place.path.contains(&Inside::Lent) || place.path.first() == Some(&Inside::Deref);
        match place.root {
            Root::Global(at) => {
                self.globals.insert(at);
            }
            Root::Local(local) if is_lent => self.held_by(local),
            Root::Local(_) => {}
        }
    }

    fn held_by(&mut self, first: LocalId) {
        let mut waiting = vec![first];
        while let Some(local) = waiting.pop() {
            if !self.seen.insert(local) {
                continue;
            }
            for place in self.sources(local) {
                match place.root {
                    Root::Global(at) => {
                        self.globals.insert(at);
                    }
                    Root::Local(from) if self.borrows(from) => waiting.push(from),
                    Root::Local(_) => {}
                }
            }
        }
    }

    fn borrows(&self, local: LocalId) -> bool {
        self.body.hold(local) != Hold::Own
            || self.program.classes.borrows(&self.body.locals[large(local.0)].kind)
    }

    fn sources(&mut self, local: LocalId) -> Vec<&'a Place> {
        let mut found = Vec::new();
        for source in self.given.of.get(&local).into_iter().flatten() {
            match source {
                Source::Value(value) => found.extend(operands(value).into_iter().filter_map(placed)),
                Source::Call(func, args) => {
                    self.called.insert(*func);
                    found.extend(args.iter().filter_map(placed).filter(|place| self.may_lend(place, local)));
                }
            }
        }
        found
    }

    fn may_lend(&self, place: &Place, into: LocalId) -> bool {
        let classes = &self.program.classes;
        let from = self.body.kind(place, classes, &self.program.values);
        let wanted = &self.body.locals[large(into.0)].kind;
        wanted.members().iter().any(|one| match one {
            Type::None => false,
            Type::Lent(inner) | Type::To(inner) => {
                inner.members().iter().any(|one| classes.may_hold(&from, one))
            }
            _ => classes.may_hold(&from, one),
        })
    }
}

fn placed(operand: &Operand) -> Option<&Place> {
    match operand {
        Operand::Refer(place, _) | Operand::Copy(place) | Operand::Move(place) | Operand::Peek(place) => {
            Some(place)
        }
        Operand::Constant(_) => None,
    }
}
