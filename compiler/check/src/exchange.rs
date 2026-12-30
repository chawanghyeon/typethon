use types::syntax::diagnostics::Span;
use types::syntax::{self as ast, ExprKind as AstKind};
use types::{ExprKind, StmtKind, Type};

use crate::Checked;
use crate::context::FnCx;

impl FnCx<'_, '_> {
    fn is_path(&self, id: ast::ExprId) -> bool {
        match &self.exprs[id].kind {
            AstKind::Name(_) => true,
            AstKind::Attribute(of, _) => self.is_path(*of),
            _ => false,
        }
    }

    pub(crate) fn exchanged(
        &mut self,
        targets: &[ast::ExprId],
        value: ast::ExprId,
        wanted: Option<&Type>,
        span: Span,
    ) -> Checked<Option<Vec<StmtKind>>> {
        let exprs = self.exprs;
        let ([target], AstKind::Tuple(given)) = (targets, &exprs[value].kind) else {
            return Ok(None);
        };
        let (AstKind::Tuple(into), [old, new]) = (&exprs[*target].kind, given.as_slice()) else {
            return Ok(None);
        };
        let ([name, place], Some(Type::Tuple(kinds))) = (into.as_slice(), wanted) else {
            return Ok(None);
        };
        let text = |id: ast::ExprId| self.world.text(self.scope.unit, id);
        let is_taken = matches!(exprs[*place].kind, AstKind::Attribute(..))
            && self.is_path(*place)
            && text(*place) == text(*old)
            && text(*place) != text(*new);
        let Some(of) = kinds.get(1).filter(|of| is_taken && !self.world.classes.is_shared(of)) else {
            return Ok(None);
        };
        let made = self.expected(*new, Some(of))?;
        let Some(new) = self.fitted(made, of) else {
            return Ok(None);
        };
        let spot = self.target(*place)?;
        self.changeable(spot)?;
        let func = self.world.library_for("exchanged", vec![of.clone()])?;
        let result = self.result_of(func, span)?;
        let old = self.add(ExprKind::Call(func, vec![spot, new]), result, span);
        let (kept, read) = self.kept(old);
        let mut out = vec![StmtKind::Set(kept, old)];
        out.extend(self.set_to(*name, read, value)?);
        Ok(Some(out))
    }
}
