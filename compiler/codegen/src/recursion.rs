use std::collections::{BTreeMap, BTreeSet};

use mir::types::{FuncId, Program};
use mir::{Body, Callee, End};

use crate::emit::Unit;

pub(crate) fn callees(callee: Callee, program: &Program) -> Vec<FuncId> {
    let func = match callee {
        Callee::Direct(func) => return vec![func],
        Callee::Virtual(func) => func,
    };
    let classes = &program.classes.0;
    let slot = classes.iter().find_map(|class| class.slots.iter().position(|one| *one == Some(func)));
    let filled = |at: usize| classes.iter().filter_map(move |class| *class.slots.get(at)?);
    slot.into_iter().flat_map(filled).collect()
}

pub(crate) fn called(body: &Body) -> impl Iterator<Item = Callee> {
    body.blocks.iter().filter_map(|block| match &block.end {
        End::Call { callee, .. } => Some(*callee),
        _ => None,
    })
}

fn calls(body: &Body, program: &Program) -> Vec<FuncId> {
    called(body).flat_map(|callee| callees(callee, program)).collect()
}

struct Visit {
    id: FuncId,
    next: usize,
}

struct Cycles {
    called: BTreeMap<FuncId, Vec<FuncId>>,
    number: BTreeMap<FuncId, usize>,
    low: BTreeMap<FuncId, usize>,
    open: Vec<FuncId>,
    running: Vec<Visit>,
    found: BTreeSet<FuncId>,
}

impl Cycles {
    fn enter(&mut self, id: FuncId) {
        let at = self.number.len();
        self.number.insert(id, at);
        self.low.insert(id, at);
        self.open.push(id);
        self.running.push(Visit { id, next: 0 });
    }

    fn lower(&mut self, id: FuncId, to: usize) {
        if let Some(low) = self.low.get_mut(&id) {
            *low = to.min(*low);
        }
    }

    fn from(&mut self, start: FuncId) {
        self.enter(start);
        while let Some(visit) = self.running.last_mut() {
            let (id, at) = (visit.id, visit.next);
            visit.next += 1;
            match self.called[&id].get(at).copied() {
                Some(callee) if !self.called.contains_key(&callee) => {}
                Some(callee) if !self.number.contains_key(&callee) => self.enter(callee),
                Some(callee) if self.open.contains(&callee) => self.lower(id, self.number[&callee]),
                Some(_) => {}
                None => self.leave(id),
            }
        }
    }

    fn leave(&mut self, id: FuncId) {
        self.running.pop();
        let low = self.low[&id];
        if let Some(caller) = self.running.last() {
            self.lower(caller.id, low);
        }
        if low == self.number[&id]
            && let Some(at) = self.open.iter().position(|one| *one == id)
        {
            let together = self.open.split_off(at);
            if together.len() > 1 || self.called[&id].contains(&id) {
                self.found.extend(together);
            }
        }
    }
}

pub(crate) fn recursive(unit: &Unit) -> BTreeSet<FuncId> {
    let mut cycles = Cycles {
        called: unit.bodies.iter().map(|body| (body.id, calls(body, unit.program))).collect(),
        number: BTreeMap::new(),
        low: BTreeMap::new(),
        open: Vec::new(),
        running: Vec::new(),
        found: BTreeSet::new(),
    };
    for body in unit.bodies {
        if !cycles.number.contains_key(&body.id) {
            cycles.from(body.id);
        }
    }
    cycles.found
}
