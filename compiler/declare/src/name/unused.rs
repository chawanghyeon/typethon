use std::collections::{BTreeMap, BTreeSet};
use types::{ExprKind, Fails, FuncId, Function};

use crate::world::World;

fn called(function: &Function) -> impl Iterator<Item = FuncId> {
    let calls = function.tree.exprs().iter().filter_map(|expr| match &expr.kind {
        ExprKind::Call(func, _) | ExprKind::Virtual(func, _) => Some(*func),
        _ => None,
    });
    calls.chain(function.stops.iter().map(|(_, fails)| *fails))
}

impl World<'_> {
    pub(crate) fn drop_unused(&mut self, fails: &Fails, calls: impl Iterator<Item = FuncId>) {
        let known: BTreeMap<FuncId, &Function> = self.done.iter().map(|done| (done.id, done)).collect();
        let written = known.keys().copied().filter(|id| self.func(*id).scope.in_program());
        let mut left: Vec<FuncId> = written.collect();
        for class in self.plain_classes().into_iter().map(|id| &self.classes[id]) {
            left.extend(
                class
                    .slots
                    .iter()
                    .flatten()
                    .chain([&class.ends, &class.shows, &class.copies].into_iter().flatten()),
            );
        }
        left.extend([fails.too_big, fails.int_by_zero, fails.modulo_by_zero, fails.float_by_zero]);
        left.extend([fails.too_deep, fails.too_early, fails.closed, fails.last_words]);
        left.extend(calls);
        let mut used = BTreeSet::new();
        while let Some(id) = left.pop() {
            if used.insert(id) {
                left.extend(known.get(&id).into_iter().flat_map(|function| called(function)));
            }
        }
        self.done.retain(|done| used.contains(&done.id));
    }
}
