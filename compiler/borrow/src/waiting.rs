use std::collections::BTreeSet;

use mir::types::syntax::diagnostics::{Code, Diagnostic, Fix, Span, large};
use mir::{Block, End, Operand, Place, Root};

use crate::held::State;
use crate::live::Live;
use crate::loans::Loans;
use crate::names::shown;
use crate::tasks::waits;

pub(crate) fn copy_first(span: Span, text: String, name: &str) -> Diagnostic {
    let help = Fix::help(format!("copy what it needs of `{name}` into a local first"));
    Diagnostic::new(Code::BorrowConflict, span, text).with(help)
}

impl Loans<'_> {
    pub(crate) fn steps_for_python(&self) -> bool {
        self.body.gives.is_some() && self.program.offered.given.contains(&self.body.id)
    }

    pub(crate) fn told_waiting(&mut self, now: &State, (live, span): (&Live, Span)) {
        let changes = self.tasks.changed_meanwhile(self.body);
        if changes.is_empty() || self.steps_for_python() {
            return;
        }
        let given = self.known.all_given();
        let mut shared = BTreeSet::new();
        for (local, held) in live.iter().filter_map(|local| Some((local, now.get(&local)?))) {
            let of = &self.body.locals[large(local.0)].kind;
            let is_closure = self.program.classes.is_closure(of);
            let in_danger = |place: &&Place| (held.is_part && !is_closure) || self.is_given(&given, place);
            let places = held.places.iter().filter(in_danger);
            shared.extend(places.filter(|place| self.is_changed(place, changes)).map(|place| place.root));
        }
        for root in shared {
            let name = shown(self.body, self.program, &Place { root, path: Vec::new() });
            if self.found.iter().any(|one| one.span == span) {
                continue;
            }
            let (at, other) =
                if waits(self.body) { ("await", "another task") } else { ("yield", "the caller") };
            let text = format!("`{name}` is borrowed across this `{at}`, where {other} can change it");
            self.found.push(copy_first(span, text, &name));
        }
    }

    pub(crate) fn told_started(&mut self, block: &Block, now: &State) {
        let End::Call { args, into: Some(into), .. } = &block.end else { return };
        if !into.whole_local().is_some_and(|local| self.tasks.is_started(self.body, local)) {
            return;
        }
        let given = self.known.all_given();
        let classes = &self.program.classes;
        for arg in args {
            let Operand::Refer(place, _) = arg else { continue };
            let of = self.body.kind(place, classes, &self.program.values);
            if classes.is_shared(&of) && !classes.is_closure(&of) {
                continue;
            }
            let base = self.base(place, now);
            let is_it =
                |place: &&Place| matches!(place.root, Root::Global(_)) && self.is_given(&given, place);
            if let Some(place) = base.places.iter().find(is_it) {
                let name = shown(self.body, self.program, place);
                let text =
                    format!("a task borrows `{name}`, which gets another value while the task may run");
                let help = format!(
                    "change what `{name}` holds in place, as with `.clear()`, or hand the task a value of its own with `own[...]`"
                );
                let told = Diagnostic::new(Code::BorrowConflict, block.span, text);
                self.found.push(told.with(Fix::help(help)));
            }
        }
    }

    fn is_changed(&self, place: &Place, changes: &BTreeSet<usize>) -> bool {
        self.tasks.may_reach((self.body, self.program), place, changes)
    }
}
