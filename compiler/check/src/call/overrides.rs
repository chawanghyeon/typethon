use types::syntax::diagnostics::{Code, Span};
use types::syntax::{self as ast};

use crate::Checked;
use crate::context::FnCx;
use declare::class::overrides::COPIES;
use declare::func::funcs::State;

impl FnCx<'_, '_> {
    pub(super) fn not_endless(&mut self, decl: &ast::Function, span: Span) -> Checked<()> {
        let is_it = |func: &&declare::func::funcs::Func| {
            matches!(func.state, State::Running) && func.decl.is_some_and(|one| std::ptr::eq(one, decl))
        };
        let mut running = self.world.funcs.iter().filter(is_it);
        let Some(first) = running.next().filter(|_| running.count() + 1 >= COPIES) else {
            return Ok(());
        };
        let name = first.home.map_or_else(
            || first.name.to_string(),
            |home| format!("{}.{}", self.world.class_decls[home].decl.name, first.name),
        );
        let text = format!(
            "`{name}` calls itself with a larger type than it was called with, so it would need endless copies, one per type"
        );
        self.fail(Code::LimitExceeded, span, text)
    }
}
