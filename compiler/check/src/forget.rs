use types::syntax::Name;
use types::syntax::diagnostics::large;
use types::{ExprId, ExprKind, FuncId, LocalId, Type};

use crate::context::FnCx;
use crate::narrow::{Narrowed, Spot, Start};

impl FnCx<'_, '_> {
    fn everywhere(&mut self, forget: impl Fn(&mut Self)) {
        forget(self);
        for at in 0..self.guards.len() {
            std::mem::swap(&mut self.narrowed, &mut self.guards[at]);
            forget(self);
            std::mem::swap(&mut self.narrowed, &mut self.guards[at]);
        }
    }

    pub(crate) fn guard(&mut self) {
        self.guards.push(self.narrowed.clone());
    }

    pub(crate) fn unguard(&mut self) -> Narrowed {
        self.guards.pop().unwrap_or_default()
    }

    pub(crate) fn after_run(&mut self, func: FuncId, changed: &[ExprId]) {
        if self.narrowed.is_empty() && self.guards.is_empty() {
            return;
        }
        let writes = self.world.writes_of(func);
        self.everywhere(|cx| {
            let before = cx.narrowed.clone();
            for one in changed {
                cx.changed_inside_of_here(*one);
            }
            cx.may_change_here();
            let mut kept = before;
            cx.world.keeps_known(&mut kept, &writes);
            cx.narrowed.extend(kept);
        });
    }

    pub(crate) fn changed(&mut self, id: ExprId) {
        self.everywhere(|cx| cx.changed_here(id));
    }

    fn changed_here(&mut self, id: ExprId) {
        let Some(spot) = self.spot(id) else {
            return;
        };
        self.narrowed.retain(|known, _| {
            let is_inside = known.start == spot.start && known.fields.starts_with(&spot.fields);
            let last = spot.fields.last();
            !is_inside && !last.is_some_and(|last| known.fields.contains(last))
        });
    }

    pub(crate) fn changed_inside_of(&mut self, id: ExprId) {
        self.everywhere(|cx| cx.changed_inside_of_here(id));
    }

    fn changed_inside_of_here(&mut self, id: ExprId) {
        let seen = match self.tree[id].kind {
            ExprKind::Member(_) => {
                self.spot(id).and_then(|spot| self.narrowed.get(&spot).cloned().map(|kind| (spot, kind)))
            }
            _ => None,
        };
        self.changed_here(id);
        self.forget_other_names(id);
        self.narrowed.extend(seen);
    }

    fn forget_other_names(&mut self, id: ExprId) {
        let own = self.of(id);
        let classes = &self.world.classes;
        if classes.is_shared(&own) {
            return;
        }
        let known = std::mem::take(&mut self.narrowed);
        let is_told = |spot: &Spot| {
            let holders = self.holders(spot);
            classes.reaches(vec![own.clone()], |one| {
                one.class().is_some_and(|one| {
                    holders.iter().any(|of| classes.is_below(*of, one) || classes.is_below(one, *of))
                })
            })
        };
        self.narrowed = known.into_iter().filter(|(spot, _)| !is_told(spot)).collect();
    }

    pub(crate) fn values_may_change(&mut self) {
        self.everywhere(|cx| cx.values_may_change_here());
    }

    fn values_may_change_here(&mut self) {
        let is_part = |of: &Type| of.members().iter().any(|one| matches!(one, Type::Part(_)));
        let kept = self.narrowed.clone();
        self.may_change_here();
        let outer = crate::nested::given_outside(self.body);
        let is_outer = |spot: &Spot| match spot.start {
            Start::Local(local) => outer.contains(&self.locals[large(local.0)].name),
            Start::Global(_) => false,
        };
        self.narrowed.retain(|spot, of| !is_part(of) || !is_outer(spot));
        self.narrowed.extend(kept.into_iter().filter(|(_, of)| !is_part(of)));
    }

    pub(crate) fn may_change(&mut self) {
        self.everywhere(|cx| cx.may_change_here());
    }

    fn may_change_here(&mut self) {
        let values = &self.world.values;
        let units = &self.world.units;
        self.narrowed.retain(|known, _| match known.start {
            Start::Global(at) => !units[values[at].unit].found.values[values[at].at].changes,
            Start::Local(local) => {
                let name = &self.locals[large(local.0)].name;
                let is_used =
                    !known.fields.is_empty() && (self.scope.unit > 0 || self.inside.1.contains(name));
                !is_used && !self.inside.0.contains(name)
            }
        });
    }

    pub(crate) fn forget(&mut self, names: &[Name]) {
        let locals: Vec<LocalId> = names.iter().filter_map(|name| self.names.get(name)).copied().collect();
        self.everywhere(|cx| cx.narrowed.retain(|known, _| !known.is_of(&locals)));
    }
}
