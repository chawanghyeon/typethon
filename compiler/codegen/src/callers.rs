use std::collections::BTreeSet;

use mir::types::FuncId;
use mir::types::syntax::diagnostics::large;
use mir::{Block, Body, Callee};

use crate::emit::Unit;
use crate::func::FuncOut;
use crate::recursion::{called, callees};

const HERE: &str = "raw_caller";
const ABOVE: &str = "raw_caller_above";
const SAVED: &str = "%called_at";
pub(crate) const GLOBAL: &str = "@called_at = internal global ptr null\n";

#[derive(Default)]
pub(crate) struct Callers {
    told: BTreeSet<FuncId>,
    above: BTreeSet<FuncId>,
}

fn passes_on(unit: &Unit, id: FuncId) -> bool {
    let signature = &unit.program.signatures[large(id.0)];
    signature.is_adapter || !signature.span.in_program()
}

impl Callers {
    pub(crate) fn of(unit: &Unit) -> Self {
        let asks = |name: &str| -> BTreeSet<FuncId> {
            let named = |id: FuncId| &*unit.program.signatures[large(id.0)].name == name;
            let is_it = |callee: Callee| matches!(callee, Callee::Direct(id) if named(id));
            unit.bodies.iter().filter(|body| called(body).any(is_it)).map(|body| body.id).collect()
        };
        let mut made = Self { told: asks(HERE), above: asks(ABOVE) };
        made.told.extend(&made.above);
        while made.grows(unit) {}
        made
    }

    fn grows(&mut self, unit: &Unit) -> bool {
        let before = self.told.len();
        if before > 0 {
            let asks = |body: &&Body| {
                let wanted = if passes_on(unit, body.id) { &self.told } else { &self.above };
                called(body).flat_map(|callee| callees(callee, unit.program)).any(|id| wanted.contains(&id))
            };
            let found: Vec<FuncId> = unit.bodies.iter().filter(asks).map(|body| body.id).collect();
            self.told.extend(found);
        }
        self.told.len() > before
    }
}

pub(crate) fn saved(name: &str) -> Option<&'static str> {
    matches!(name, HERE | ABOVE).then_some(SAVED)
}

impl FuncOut<'_, '_> {
    pub(crate) fn keeps_caller(&mut self) {
        if self.out.callers.told.contains(&self.body.id) {
            self.add(&format!("{SAVED} = load ptr, ptr @called_at\n  store ptr null, ptr @called_at"));
        }
    }

    pub(crate) fn forgets_caller(&mut self, callee: Callee) {
        if matches!(callee, Callee::Virtual(_)) && !self.out.callers.told.is_empty() {
            self.add("store ptr null, ptr @called_at");
        }
    }

    pub(crate) fn tells_caller(&mut self, callee: Callee, block: &Block) {
        let callers = &self.out.callers;
        if callers.told.is_empty() {
            return;
        }
        let reached = callees(callee, self.out.unit.program);
        let is_any = |of: &BTreeSet<FuncId>| reached.iter().any(|id| of.contains(id));
        if !is_any(&callers.told) {
            return;
        }
        let place = if is_any(&callers.above) || passes_on(self.out.unit, self.body.id) {
            SAVED.to_owned()
        } else {
            self.trace_place(block.span)
        };
        self.add(&format!("store ptr {place}, ptr @called_at"));
    }
}
