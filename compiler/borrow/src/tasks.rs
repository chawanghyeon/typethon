use std::collections::{BTreeMap, BTreeSet};

use mir::types::{FuncId, LocalId, Type};
use mir::{Body, End, Operand, StepKind, Value, operands};

use crate::summary::Summaries;

pub(crate) struct Tasks {
    beside: BTreeSet<FuncId>,
    in_tasks: BTreeSet<usize>,
    anywhere: BTreeSet<usize>,
}

fn waits(body: &Body) -> bool {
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

fn handed_on(body: &Body, known: &Summaries) -> BTreeSet<FuncId> {
    let made = made_in(body, known);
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
        Operand::Move(place) => made.get(&place.whole_local()?),
        _ => None,
    });
    moved.flatten().copied().collect()
}

impl Tasks {
    pub(crate) fn new(bodies: &[Body], known: &Summaries) -> Self {
        let waiting: Vec<FuncId> = bodies.iter().filter(|body| waits(body)).map(|body| body.id).collect();
        let inside = known.reached(waiting);
        let started: Vec<FuncId> = bodies
            .iter()
            .filter(|body| inside.contains(&body.id))
            .flat_map(|body| handed_on(body, known))
            .collect();
        let in_tasks = known.changes(&started);
        let anywhere = if started.is_empty() { BTreeSet::new() } else { known.all_changes() };
        Self { beside: known.reached(started), in_tasks, anywhere }
    }

    pub(crate) fn changed_meanwhile(&self, body: &Body) -> &BTreeSet<usize> {
        if self.beside.contains(&body.id) { &self.anywhere } else { &self.in_tasks }
    }
}
