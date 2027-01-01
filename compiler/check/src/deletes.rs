use types::syntax::diagnostics::{Code, Span, large};
use types::syntax::{self as ast, ExprKind as Ast};
use types::{ExprKind, StmtKind};

use crate::context::FnCx;
use crate::{Checked, Failed};

impl FnCx<'_, '_> {
    pub(crate) fn deleted(&mut self, targets: &[ast::ExprId], span: Span) -> Checked<Vec<StmtKind>> {
        let made: Vec<Checked<StmtKind>> = targets.iter().map(|target| self.deletes(*target, span)).collect();
        made.into_iter().collect()
    }

    fn deletes(&mut self, target: ast::ExprId, span: Span) -> Checked<StmtKind> {
        let exprs = self.exprs;
        match &exprs[target].kind {
            Ast::Name(name) => {
                let place = self.named(name, exprs[target].span)?;
                let ExprKind::Local(local) = self.tree[place].kind else {
                    return self.unsupported("`del` of a module value", span);
                };
                if large(local.0) < self.modes.len() && self.is_borrowed(local) {
                    return self.unsupported("`del` of a parameter that the caller lends", span);
                }
                self.changed(place);
                Ok(StmtKind::Delete(local))
            }
            Ast::Subscript(of, at) => {
                let made = self.expr(*of)?;
                if let (Ast::Slice(ends), Some(func)) =
                    (&exprs[*at].kind, self.method_of(made, "__delslice__"))
                {
                    self.changeable(made)?;
                    let ends = self.slice_ends(ends, span)?;
                    return Ok(StmtKind::Expr(self.send(func, made, ends, span)?));
                }
                if let Some(gone) = self.key_deleted(made, *at, exprs[target].span)? {
                    return Ok(gone);
                }
                let Some(func) = self.method_of(made, "__delitem__") else {
                    let text = format!("cannot delete an item of {}", self.of(made));
                    return self.fail(Code::UnsupportedOperator, span, text);
                };
                self.changeable(made)?;
                let params = self.world.func(func).params.clone().ok_or(Failed)?;
                let wanted = params.get(1).map(|param| param.kind.clone());
                let key = self.expected(*at, wanted.as_ref())?;
                let key = wanted.and_then(|wanted| self.fitted(key, &wanted)).unwrap_or(key);
                Ok(StmtKind::Expr(self.send(func, made, vec![key], span)?))
            }
            _ => self.unsupported("`del` of this", span),
        }
    }
}
