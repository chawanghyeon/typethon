use std::collections::BTreeSet;

use mir::types::Hold;
use mir::types::syntax::diagnostics::{Code, Diagnostic, Fix, Span, large};
use mir::{Place, Root};

use crate::held::State;
use crate::live::Live;
use crate::loans::Loans;
use crate::names::shown;

pub(crate) fn copy_first(span: Span, text: String, name: &str) -> Diagnostic {
    let help = Fix::help(format!("copy what it needs of `{name}` into a local first"));
    Diagnostic::new(Code::BorrowConflict, span, text).with(help)
}

impl Loans<'_> {
    pub(crate) fn told_waiting(&mut self, now: &State, (live, span): (&Live, Span)) {
        let changes = self.tasks.changed_meanwhile(self.body);
        if changes.is_empty() {
            return;
        }
        let given = self.known.all_given();
        let mut shared = BTreeSet::new();
        for (local, held) in live.iter().filter_map(|local| Some((local, now.get(local)?))) {
            let of = &self.body.locals[large(local.0)].kind;
            let is_iterator = self.program.classes.is_iterator(of);
            let has_field = |place: &&Place| !is_iterator || self.is_given(&given, place);
            if held.is_part || is_iterator {
                shared.extend(
                    held.places
                        .iter()
                        .filter(has_field)
                        .filter(|place| self.is_changed(place, changes))
                        .map(|place| place.root),
                );
            }
        }
        for root in shared {
            let name = shown(self.body, self.program, &Place { root, path: Vec::new() });
            if self.found.iter().any(|one| one.span == span) {
                continue;
            }
            let text = format!("`{name}` is borrowed across this `await`, where another task can change it");
            self.found.push(copy_first(span, text, &name));
        }
    }

    fn is_changed(&self, place: &Place, changes: &BTreeSet<usize>) -> bool {
        match place.root {
            Root::Global(at) => changes.contains(&at),
            Root::Local(local) => {
                let of = &self.body.locals[large(local.0)].kind;
                let is_lent = large(local.0) < self.body.params.len() && self.body.hold(local) == Hold::Ref;
                is_lent
                    && changes
                        .iter()
                        .any(|at| self.program.classes.may_hold(&self.program.values[*at].kind, of))
            }
        }
    }
}
