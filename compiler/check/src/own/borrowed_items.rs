use types::{ExprId, Mode, StmtKind, Type};

use crate::context::FnCx;
use crate::expr::displays::Step;

impl FnCx<'_, '_> {
    pub(crate) fn lent_steps(&mut self, steps: &mut [Step], mode: Mode, of: Type) -> (Vec<StmtKind>, Type) {
        let mut before = Vec::new();
        let is_apart = |step: &Step| step.around.is_empty() && !step.is_whole && step.made.len() == 1;
        let is_lent = |step: &Step| self.holds_places(&step.made);
        if mode != Mode::Read || !steps.iter().all(is_apart) || !steps.iter().any(is_lent) {
            return (before, of);
        }
        for step in steps {
            let made = self.fitted(step.made[0], &of).unwrap_or(step.made[0]);
            step.made[0] = if self.spot(made).is_some() { made } else { self.made_first(made, &mut before) };
        }
        (before, self.world.lented(&of))
    }

    pub(crate) fn holds_places(&self, column: &[ExprId]) -> bool {
        let is_place = |made: &ExprId| {
            self.spot(*made).is_some() && !self.world.classes.is_shared(&self.of(*made)) && self.lends(*made)
        };
        !column.is_empty() && column.iter().all(is_place)
    }
}
