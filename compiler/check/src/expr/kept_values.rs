use types::syntax::Many;
use types::{ExprId, Part, Type, Which};

use crate::context::FnCx;
use crate::expr::displays::Step;
use declare::name::names::{classes, functions};

impl FnCx<'_, '_> {
    pub(super) fn kept_in_any(&mut self, made: ExprId) -> Option<ExprId> {
        let (of, span) = (self.of(made), self.tree[made].span);
        if self.world.func_type(&of).is_some() {
            return self.made_by(functions::ANY_CALLED, vec![of], vec![made], span);
        }
        let kind = self.kind_name(&of);
        let kind = self.text_literal(&kind, span);
        self.made_by(functions::ANY_KEPT, vec![of], vec![made, kind], span)
    }

    pub(crate) fn given_whole(&mut self, made: ExprId, wanted: &Type) -> Option<ExprId> {
        let held = wanted.without(|one| *one == Type::None);
        self.world.args_as(&held, classes::GIVEN)?;
        let (of, span) = (self.of(made), self.tree[made].span);
        if self.world.fits(&of, wanted) {
            return None;
        }
        let made = self.made_by(functions::GIVEN, vec![of], vec![made], span)?;
        self.fitted(made, wanted)
    }

    pub(super) fn is_kept(&self, of: &Type) -> bool {
        of.class().is_some()
    }

    pub(super) fn kept_read(&mut self, made: ExprId, wanted: &Type) -> Option<ExprId> {
        let span = self.tree[made].span;
        let is_call = self.world.func_type(wanted).is_some();
        let shown = self.text_literal(&wanted.to_string(), span);
        let name = if is_call { functions::CALL_AS } else { functions::KEPT_AS };
        self.made_by(name, vec![wanted.clone()], vec![made, shown], span)
    }

    pub(super) fn part_of_any(&mut self, made: ExprId, faults: ExprId, part: &Part) -> Option<ExprId> {
        let Which::Values(all) = &part.which else {
            return self.read_any(made, faults, &part.of);
        };
        let span = self.tree[made].span;
        let mut options = Vec::new();
        for one in all {
            let value = self.literal(&one.literal(), span).ok()?;
            options.push(Step::of(self.any_of(value, span)?));
        }
        let any = self.world.any_type().ok()?;
        let options = self.filled(Many::List, options, vec![any], span).ok()?;
        let found = self.library(functions::TO_ONE_OF, vec![made, options, faults], span).ok()?;
        self.read_any(found, faults, &part.of)
    }
}
