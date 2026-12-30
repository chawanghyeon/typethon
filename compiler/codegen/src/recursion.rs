use std::collections::{HashMap, HashSet};

use mir::types::FuncId;
use mir::{Body, End};

fn calls(body: &Body) -> Vec<FuncId> {
    let called = body.blocks.iter().filter_map(|block| match &block.end {
        End::Call { func, .. } => Some(*func),
        _ => None,
    });
    called.collect()
}

struct Visit {
    id: FuncId,
    next: usize,
}

struct Cycles {
    called: HashMap<FuncId, Vec<FuncId>>,
    number: HashMap<FuncId, usize>,
    low: HashMap<FuncId, usize>,
    open: Vec<FuncId>,
    running: Vec<Visit>,
    found: HashSet<FuncId>,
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

pub(crate) fn recursive(bodies: &[Body]) -> HashSet<FuncId> {
    let mut cycles = Cycles {
        called: bodies.iter().map(|body| (body.id, calls(body))).collect(),
        number: HashMap::new(),
        low: HashMap::new(),
        open: Vec::new(),
        running: Vec::new(),
        found: HashSet::new(),
    };
    for body in bodies {
        if !cycles.number.contains_key(&body.id) {
            cycles.from(body.id);
        }
    }
    cycles.found
}
