use types::syntax::diagnostics::Span;
use types::syntax::{self as ast, ExprKind as Ast, Many};
use types::{ExprId, ExprKind, StmtKind, Type};

use crate::context::FnCx;
use crate::{Checked, Failed};
use declare::name::names::classes;

impl FnCx<'_, '_> {
    fn is_text_of(&self, one: ast::ExprId, other: ast::ExprId) -> bool {
        self.world.text(self.scope.unit, one) == self.world.text(self.scope.unit, other)
    }

    fn owns_items(&self, of: Option<&Type>) -> bool {
        let args = of.and_then(|of| self.world.args_as(of, classes::LIST));
        let is_owned = |one: &Type| !self.world.classes.is_shared(one) && !self.world.classes.borrows(one);
        self.scope.in_program() && args.is_some_and(|args| args.iter().all(is_owned))
    }

    pub(crate) fn trimmed(
        &mut self,
        (target, value): (ast::ExprId, ast::ExprId),
        wanted: Option<&Type>,
        span: Span,
    ) -> Checked<Option<Vec<StmtKind>>> {
        let is_place = matches!(self.exprs[target].kind, Ast::Name(_) | Ast::Attribute(..));
        if !is_place || !self.owns_items(wanted) {
            return Ok(None);
        }
        let Some((keep, given)) = self.part_kept((target, value), wanted, span)? else {
            return Ok(None);
        };
        let place = self.target(target)?;
        self.changeable(place)?;
        let mut out = Vec::new();
        let given = given.into_iter().map(|one| self.made_first(one, &mut out)).collect();
        let keep = self.method_of(place, keep).ok_or(Failed)?;
        out.push(StmtKind::Expr(self.send(keep, place, given, span)?));
        self.changed(place);
        Ok(Some(out))
    }

    fn part_kept(
        &mut self,
        (target, value): (ast::ExprId, ast::ExprId),
        wanted: Option<&Type>,
        span: Span,
    ) -> Checked<Option<(&'static str, Vec<ExprId>)>> {
        let exprs = self.exprs;
        match &exprs[value].kind {
            Ast::Subscript(of, at)
                if matches!(exprs[*at].kind, Ast::Slice(_)) && self.is_text_of(*of, target) =>
            {
                let made = self.expected(value, wanted)?;
                let ExprKind::Call(_, args) = &self.tree[made].kind else {
                    return Err(Failed);
                };
                Ok(Some(("keep_slice", args[1..].to_vec())))
            }
            Ast::Many { how: Many::List, made, over, .. } => match over.as_slice() {
                [one] if self.is_text_of(one.items, target) && self.is_text_of(one.target, *made) => {
                    Ok(Some(("keep_at", vec![self.places_kept(over, span)?])))
                }
                _ => Ok(None),
            },
            _ => Ok(None),
        }
    }
}
