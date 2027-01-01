use mir::types::syntax::diagnostics::large;
use mir::types::{Hold, LocalId};
use mir::{Place, Root};

use crate::held::{Held, State, overlap};
use crate::loans::Loans;

impl Loans<'_> {
    pub(crate) fn copied_out(&self, place: &Place, now: &State) -> Held {
        let (classes, values) = (&self.program.classes, &self.program.values);
        let of = self.body.kind(place, classes, values);
        let mut held = self.carried(place, now);
        held.places.retain(|one| match one.root {
            Root::Local(local) if self.borrows(local) => {
                classes.may_own(&self.body.kind(one, classes, values), &of)
            }
            _ => true,
        });
        held
    }

    pub(crate) fn is_hit(
        &self,
        holder: LocalId,
        held: &Held,
        (how, place, base): (&str, &Place, &Held),
    ) -> bool {
        let is_it = |one: &Place| base.places.iter().any(|place| overlap(place, one));
        let is_change = how == "change";
        let is_kept = is_change && base.is_part && self.walks(holder, held, (place, base));
        held.places.iter().any(is_it) && !is_kept || is_change && held.copied.iter().any(is_it)
    }

    fn walks(&self, holder: LocalId, held: &Held, (place, base): (&Place, &Held)) -> bool {
        let (classes, values) = (&self.program.classes, &self.program.values);
        let local = &self.body.locals[large(holder.0)];
        let is_walk = local.name.is_empty() && self.body.hold(holder) == Hold::Ref && !held.is_part;
        let (whole, part) = (&local.kind, self.body.kind(place, classes, values));
        let is_same = base.places.iter().all(|one| held.places.contains(one));
        is_walk && is_same && held.places.len() == 1 && part != *whole && !classes.may_own(&part, whole)
    }
}
