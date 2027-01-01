use types::syntax::Name;
use types::syntax::diagnostics::{Code, Fix, Span};
use types::{ExprId, ExprKind as Made};

use crate::Checked;
use crate::context::FnCx;

impl FnCx<'_, '_> {
    pub(crate) fn method_read<T>(&mut self, of: ExprId, name: &Name, span: Span) -> Checked<T> {
        let sources = self.world.input.sources;
        let (receiver, written) = (sources.text(self.tree[of].span), sources.text(span));
        let is_held = matches!(self.tree[of].kind, Made::Field(..));
        let again = if is_held { format!(", which reads `{receiver}` again") } else { String::new() };
        let help = || Fix::help(format!("write `{written}(...)` at each call{again}"));
        let fix = self.world.called_in_place(span).unwrap_or_else(help);
        let text = format!("`{name}` is a method of {}, so it is called where it is written", self.of(of));
        self.fail_with(Code::UnresolvedAttribute, span, text, fix)
    }
}
