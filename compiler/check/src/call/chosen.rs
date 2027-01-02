use types::syntax::diagnostics::{Span, large};
use types::syntax::{Compare, Literal, Name};
use types::{ClassId, ExprId, ExprKind, StmtKind, Type};

use crate::context::FnCx;
use crate::{Checked, Failed};

impl FnCx<'_, '_> {
    pub(super) fn call_named(
        &mut self,
        own: ExprId,
        (start, name): (ExprId, ExprId),
        span: Span,
    ) -> Checked<ExprId> {
        let class = self.of(own).class().ok_or(Failed)?;
        let ExprKind::Literal(Literal::Str(start)) = self.tree[start].kind.clone() else {
            return Err(Failed);
        };
        let mut chosen = self.truth_of(false, span);
        for method in self.methods_from(class, &start) {
            let func = self.world.method(class, &method).ok_or(Failed)?;
            let sent = self.send(func, own, Vec::new(), span)?;
            let done = self.truth_of(true, span);
            let done = self.blocked(vec![StmtKind::Expr(sent)], done, span);
            let text = self.text_literal(&method[start.len()..], span);
            let is = self.compared(Compare::Eq, name, text, span)?;
            chosen = self.add(ExprKind::Choice(is, done, chosen), Type::Bool, span);
        }
        Ok(chosen)
    }

    pub(super) fn letter_written(&self, value: ExprId) -> Option<i64> {
        let ExprKind::Literal(Literal::Str(text)) = &self.tree[value].kind else { return None };
        let mut letters = text.chars();
        letters.next().filter(|_| letters.next().is_none()).map(|letter| i64::from(u32::from(letter)))
    }

    fn methods_from(&self, class: ClassId, start: &str) -> Vec<Name> {
        let lineage = self.world.lineage(self.world.infos[large(class.0)].decl);
        let mut found: Vec<Name> =
            lineage.into_iter().flat_map(|home| self.world.class_decls[home].method_names()).collect();
        found.retain(|name| name.starts_with(start));
        found.sort_unstable();
        found.dedup();
        found
    }
}
