use std::collections::{BTreeMap, BTreeSet};

use mir::types::syntax::diagnostics::large;
use mir::types::{FuncId, Hold, LocalId, Program, Type};
use mir::{Body, End, Operand, Place, Root, StepKind, Value, operands};

use crate::summary::Summaries;

pub(crate) struct Tasks {
    beside: BTreeSet<FuncId>,
    in_tasks: BTreeSet<usize>,
    anywhere: BTreeSet<usize>,
    started: BTreeSet<(FuncId, LocalId)>,
}

pub(crate) fn waits(body: &Body) -> bool {
    body.gives == Some(Type::None)
}

fn made_in(body: &Body, known: &Summaries) -> BTreeMap<LocalId, Vec<FuncId>> {
    let mut made: BTreeMap<LocalId, Vec<FuncId>> = BTreeMap::new();
    for block in &body.blocks {
        if let End::Call { callee, into: Some(into), .. } = &block.end
            && let (Some(local), true) = (into.whole_local(), known.makes_iterator(*callee))
        {
            made.entry(local).or_default().extend(known.called(*callee));
        }
    }
    while passes_on(body, &mut made) {}
    made
}

fn passes_on(body: &Body, made: &mut BTreeMap<LocalId, Vec<FuncId>>) -> bool {
    let mut grew = false;
    for step in body.blocks.iter().flat_map(|block| &block.steps) {
        if let StepKind::Set(into, Value::Use(Operand::Move(from))) = &step.kind
            && let (Some(into), Some(from)) = (into.whole_local(), from.whole_local())
            && let Some(more) = made.get(&from).cloned()
        {
            let known = made.entry(into).or_default();
            let count = known.len();
            known.extend(more);
            known.sort_unstable();
            known.dedup();
            grew |= known.len() > count;
        }
    }
    grew
}

fn handed_on(body: &Body, made: &BTreeMap<LocalId, Vec<FuncId>>) -> BTreeSet<LocalId> {
    let kept = body.blocks.iter().flat_map(|block| &block.steps).flat_map(|step| match &step.kind {
        StepKind::Set(_, Value::Use(_)) => Vec::new(),
        StepKind::Set(_, value) => operands(value),
        _ => Vec::new(),
    });
    let given = body.blocks.iter().flat_map(|block| match &block.end {
        End::Call { args, .. } => args.iter().collect(),
        _ => Vec::new(),
    });
    let moved = kept.chain(given).filter_map(|operand| match operand {
        Operand::Move(place) => place.whole_local().filter(|local| made.contains_key(local)),
        _ => None,
    });
    let mut handed: BTreeSet<LocalId> = moved.collect();
    while came_from(body, &mut handed) {}
    handed
}

fn came_from(body: &Body, handed: &mut BTreeSet<LocalId>) -> bool {
    let before = handed.len();
    for step in body.blocks.iter().flat_map(|block| &block.steps) {
        if let StepKind::Set(into, Value::Use(Operand::Move(from))) = &step.kind
            && into.whole_local().is_some_and(|into| handed.contains(&into))
        {
            handed.extend(from.whole_local());
        }
    }
    handed.len() > before
}

impl Tasks {
    pub(crate) fn new(bodies: &[Body], known: &Summaries, program: &Program) -> Self {
        let waiting: Vec<FuncId> = bodies.iter().filter(|body| waits(body)).map(|body| body.id).collect();
        let coroutines: BTreeSet<FuncId> = waiting.iter().copied().collect();
        let inside = known.reached(waiting);
        let started_in = |body: &Body| {
            let made = made_in(body, known);
            let handed = handed_on(body, &made).into_iter();
            handed.filter_map(|local| Some((body.id, local, made.get(&local)?.clone()))).collect::<Vec<_>>()
        };
        let handed: Vec<(FuncId, LocalId, Vec<FuncId>)> =
            bodies.iter().filter(|body| inside.contains(&body.id)).flat_map(started_in).collect();
        let steps = |id: &&FuncId| program.signatures[large(id.0)].yields;
        let stepped = program.offered.given.iter().filter(steps);
        let started: Vec<FuncId> =
            handed.iter().flat_map(|(.., made)| made).chain(stepped).copied().collect();
        let is_coroutine = |made: &[FuncId]| made.iter().any(|func| coroutines.contains(func));
        let locals = handed.iter().filter(|(.., made)| is_coroutine(made));
        let locals = locals.map(|(body, local, _)| (*body, *local)).collect();
        let in_tasks = known.changes(&started);
        let anywhere = if started.is_empty() { BTreeSet::new() } else { known.all_changes() };
        Self { beside: known.reached(started), in_tasks, anywhere, started: locals }
    }

    pub(crate) fn is_started(&self, body: &Body, local: LocalId) -> bool {
        self.started.contains(&(body.id, local))
    }

    pub(crate) fn may_reach(
        &self,
        (body, program): (&Body, &Program),
        place: &Place,
        changes: &BTreeSet<usize>,
    ) -> bool {
        match place.root {
            Root::Global(at) => changes.contains(&at),
            Root::Local(local) => {
                let of = &body.locals[large(local.0)].kind;
                let is_lent = large(local.0) < body.params.len() && body.hold(local) == Hold::Ref;
                let may_hold = |at: &usize| program.classes.may_hold(&program.values[*at].kind, of);
                is_lent && changes.iter().any(may_hold)
            }
        }
    }

    pub(crate) fn changed_meanwhile(&self, body: &Body) -> &BTreeSet<usize> {
        if self.beside.contains(&body.id) { &self.anywhere } else { &self.in_tasks }
    }
}
