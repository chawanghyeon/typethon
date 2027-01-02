use std::collections::BTreeSet;

use mir::types::syntax::diagnostics::{Code, Diagnostic, Fix, Span, large};
use mir::types::{Hold, LocalId, Type};
use mir::{Place, Root, Step, StepKind};

use crate::held::{State, overlap};
use crate::live::Live;
use crate::loans::Loans;
use crate::names::shown;

pub(crate) const TWO_FIRST: &str = "work out one of the two in a variable first";

impl Loans<'_> {
    pub(crate) fn read(&mut self, place: &Place, now: &State, (live, span): (&Live, Span)) {
        if now.values().all(|held| held.changed.is_empty()) {
            return;
        }
        let base = self.base(place, now);
        let is_it = |one: &Place| {
            matches!(one.root, Root::Local(_)) && base.places.iter().any(|place| overlap(place, one))
        };
        let changer = live.iter().filter(|one| !base.through.contains(one)).find(|one| {
            let of = &self.body.locals[large(one.0)].kind;
            self.program.classes.holds_on(of)
                && now.get(one).is_some_and(|held| held.changed.iter().any(is_it))
        });
        let Some(changer) = changer else { return };
        let name = shown(self.body, self.program, place);
        let changer = &self.body.locals[large(changer.0)];
        let by = &changer.name;
        if changer.kind.class().is_some_and(|class| self.program.classes[class].is_manager) {
            let text = format!("cannot use `{name}` inside a `with` block that was given it to change");
            let help = "name what the block is given after `as`, and use that name inside";
            self.found.push(Diagnostic::new(Code::BorrowConflict, span, text).with(Fix::help(help)));
            return;
        }
        if !self.program.classes.is_iterator(&changer.kind) && !by.is_empty() {
            let text = format!("cannot use `{name}` while `{by}`, which works on it, is used again below");
            let help = format!("finish with `{by}` first, or make it again after this");
            self.found.push(Diagnostic::new(Code::BorrowConflict, span, text).with(Fix::help(help)));
            return;
        }
        let text = if by.is_empty() {
            format!("cannot use `{name}` while a loop changes its elements")
        } else {
            format!("cannot use `{name}` while iterator `{by}` changes its elements")
        };
        let help = "loop over a list of the keys or positions, and read each item where it changes";
        self.found.push(Diagnostic::new(Code::BorrowConflict, span, text).with(Fix::help(help)));
    }

    pub(crate) fn conflict(
        &mut self,
        place: &Place,
        how: &str,
        now: &State,
        (holder, span): (LocalId, Span),
    ) {
        let how = if how == "end" { "change" } else { how };
        let owner = self.base(place, now).places.into_iter().next();
        let name = [Some(place), owner.as_ref()].into_iter().flatten();
        let name = name
            .map(|one| shown(self.body, self.program, one))
            .find(|name| !name.is_empty() && !name.starts_with('$'));
        let name = name.unwrap_or_default();
        let named = self.conflict_with_name(&name, how, holder);
        let (text, help) = named.unwrap_or_else(|| self.conflict_with_hidden(&name, how, (holder, span)));
        self.found.push(Diagnostic::new(Code::BorrowConflict, span, text).with(Fix::help(help)));
    }

    fn conflict_with_name(&self, name: &str, how: &str, holder: LocalId) -> Option<(String, String)> {
        let by = &self.body.locals[large(holder.0)].name;
        let of = &self.body.locals[large(holder.0)].kind;
        if by.is_empty() {
            return None;
        }
        if self.program.classes.holds_on(of) {
            let text = format!("cannot {how} `{name}` while iterator `{by}` borrows it");
            return Some((text, format!("finish with `{by}` first, or give it a copy")));
        }
        if self.program.classes.borrows(of) && !matches!(of, Type::To(_)) {
            let text =
                format!("cannot {how} `{name}` while the list `{by}` still holds items borrowed from it");
            return Some((text, format!("finish with the list `{by}` first, or fill it with copies")));
        }
        if self.body.hold(holder) != Hold::Ref && !self.borrows(holder) {
            return None;
        }
        let advice = format!(
            "finish with `{by}` first and read it again after this, or copy what you need of it into a local"
        );
        if name.is_empty() {
            return Some((format!("`{by}` still borrows the value that a new one replaces here"), advice));
        }
        Some((format!("cannot {how} `{name}` while `{by}` borrows it"), advice))
    }

    fn goes_round(&self, holder: LocalId, span: Span) -> bool {
        let blocks = &self.body.blocks;
        let gives =
            |step: &Step| matches!(&step.kind, StepKind::Set(into, _) if into.whole_local() == Some(holder));
        let is_start = |at: usize| blocks[at].steps.iter().any(gives);
        let is_here =
            |at: usize| blocks[at].span == span || blocks[at].steps.iter().any(|step| step.span == span);
        (0..blocks.len()).filter(|at| is_here(*at)).any(|here| {
            let (mut left, mut seen) = (blocks[here].next(), BTreeSet::new());
            while let Some(at) = left.pop().map(|at| large(at.0)) {
                if at == here {
                    return true;
                }
                if !is_start(at) && seen.insert(at) {
                    left.extend(blocks[at].next());
                }
            }
            false
        })
    }

    fn conflict_with_hidden(
        &self,
        name: &str,
        how: &str,
        (holder, span): (LocalId, Span),
    ) -> (String, String) {
        let of = &self.body.locals[large(holder.0)].kind;
        if self.body.hold(holder) != Hold::Ref && !self.program.classes.holds_on(of) {
            if name.is_empty() {
                let text = "this takes a part out of a value that ends with this statement";
                return (text.to_owned(), "keep the value in a variable first".to_owned());
            }
            return (format!("`{name}` is borrowed by another argument of this call"), TWO_FIRST.to_owned());
        }
        if !self.goes_round(holder, span) {
            let text =
                format!("cannot {how} `{name}` while this statement, or a `with` around it, still uses it");
            let help = "make the change in a statement of its own, before the value is read or after it";
            return (text, help.to_owned());
        }
        let help = "make the changes after the loop, loop over a copy, or give a new value a name of its own";
        (format!("cannot {how} `{name}` while looping over it"), help.to_owned())
    }
}
