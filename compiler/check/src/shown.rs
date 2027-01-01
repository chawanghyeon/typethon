use std::collections::BTreeSet;
use types::ExprId;
use types::syntax::diagnostics::{Code, Span};

use crate::Checked;
use crate::context::FnCx;

impl FnCx<'_, '_> {
    pub(crate) fn can_show(&mut self, value: ExprId, span: Span, is_text: bool) -> Checked<()> {
        if !self.scope.in_program() || !span.in_program() {
            return Ok(());
        }
        let Some(of) = self.world.unshown(&self.of(value), is_text, &mut BTreeSet::new()) else {
            return Ok(());
        };
        let at = self.tree[value].span;
        let at = if at.in_program() { at } else { span };
        let text = format!("cannot show `{of}`: CPython prints its address");
        match of.class() {
            Some(class) => {
                let fix = self.world.written_repr(class);
                self.fail_with(Code::InvalidArgumentType, at, text, fix)
            }
            None => self.fail(Code::InvalidArgumentType, at, text),
        }
    }
}
