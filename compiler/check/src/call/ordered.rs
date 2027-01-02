use types::Type;
use types::syntax::diagnostics::{Code, Fix, Span};
use types::syntax::{self as ast, ExprKind as Ast};

use crate::Checked;
use crate::context::FnCx;

const UNORDERED: [&str; 3] = ["Mapping", "Set", "MappingView"];

impl FnCx<'_, '_> {
    pub(super) fn view_has_order(&mut self, given: ast::ExprId) -> Checked<()> {
        let Ast::Call(call) = &self.exprs[given].kind else {
            return Ok(());
        };
        let text = self.world.text(self.scope.unit, call.callee);
        if text == "range" {
            Ok(())
        } else {
            self.no_order(&format!("`{text}(...)`"), self.exprs[given].span)
        }
    }

    pub(super) fn has_order(&mut self, got: &Type, span: Span) -> Checked<()> {
        let is_bare = UNORDERED.iter().any(|form| self.world.takes_part(got, form));
        let name = got.class().map(|class| &*self.world.classes[class].name);
        let is_builtin = matches!(name, Some("set" | "frozenset" | "dict"));
        if is_bare || is_builtin || self.world.classes.is_iterator(got) {
            return self.no_order(&format!("`{got}`"), span);
        }
        Ok(())
    }

    fn no_order(&mut self, got: &str, span: Span) -> Checked<()> {
        let text = format!("{got} has no positions, which a `Sequence` is read by");
        let fix = Fix::help("make a list of the items first, as `list(...)` or `sorted(...)`");
        self.fail_with(Code::InvalidArgumentType, span, text, fix)
    }
}
