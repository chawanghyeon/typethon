use types::syntax::diagnostics::{Code, Fix, Span, large};
use types::syntax::{self as ast, ExprKind as Ast, Name};
use types::{ExprId, ExprKind, StmtKind, Type};

use crate::context::FnCx;
use crate::{Checked, Failed};
use declare::name::names::{classes, functions};

impl FnCx<'_, '_> {
    pub(crate) fn deleted(&mut self, targets: &[ast::ExprId], span: Span) -> Checked<Vec<StmtKind>> {
        let made: Vec<Checked<StmtKind>> = targets.iter().map(|target| self.deletes(*target, span)).collect();
        made.into_iter().collect()
    }

    fn deletes(&mut self, target: ast::ExprId, span: Span) -> Checked<StmtKind> {
        let exprs = self.exprs;
        let at = exprs[target].span;
        match &exprs[target].kind {
            Ast::Name(name) => self.name_deleted(name, at, span),
            Ast::Subscript(of, key) => {
                let made = self.expr(*of)?;
                self.item_deleted(made, *key, (at, span))
            }
            _ => self.unsupported("`del` of this", span),
        }
    }

    fn name_deleted(&mut self, name: &Name, at: Span, span: Span) -> Checked<StmtKind> {
        if !self.is_variable(name) && self.world.bound(self.scope.unit, name).is_some() {
            let text = format!("`{name}` is not a variable of this function, so `del` finds nothing");
            return self.fail(Code::UnresolvedReference, at, text);
        }
        let place = self.named(name, at)?;
        let ExprKind::Local(local) = self.tree[place].kind else {
            return self.unsupported("`del` of a module value", span);
        };
        if large(local.0) < self.modes.len() && self.is_borrowed(local) {
            return self.unsupported("`del` of a parameter that the caller lends", span);
        }
        self.changed(place);
        Ok(StmtKind::Delete(local))
    }

    fn item_deleted(
        &mut self,
        made: ExprId,
        key: ast::ExprId,
        (at, span): (Span, Span),
    ) -> Checked<StmtKind> {
        if self.is_package(&self.of(made)) {
            let key = self.package_key(key)?;
            return self.library(functions::PACKAGE_DELETE, vec![made, key], span).map(StmtKind::Expr);
        }
        if let (Ast::Slice(ends), Some(func)) = (&self.exprs[key].kind, self.method_of(made, "__delslice__"))
        {
            self.changeable(made)?;
            let ends = self.slice_ends(ends, span)?;
            return Ok(StmtKind::Expr(self.send(func, made, ends, span)?));
        }
        if let Some(gone) = self.key_deleted(made, key, at)? {
            return Ok(gone);
        }
        let Some(func) = self.method_of(made, "__delitem__") else {
            return self.keeps_items(made, at, span);
        };
        let params = self.world.func(func).params.clone().ok_or(Failed)?;
        self.changes_by(made, "__delitem__", self.tree[made].span)?;
        let wanted = params.get(1).map(|param| param.kind.clone());
        let key = self.expected(key, wanted.as_ref())?;
        let key = wanted.and_then(|wanted| self.fitted(key, &wanted)).unwrap_or(key);
        Ok(StmtKind::Expr(self.send(func, made, vec![key], span)?))
    }

    fn keeps_items<T>(&mut self, made: ExprId, at: Span, span: Span) -> Checked<T> {
        let of = self.of(made);
        if matches!(of, Type::Tuple(_)) || self.world.args_as(&of, classes::TUPLE).is_some() {
            let fix = Fix::help("build a new tuple");
            let text = "a tuple cannot be changed in place".to_owned();
            return self.fail_with(Code::InvalidAssignment, at, text, fix);
        }
        self.fail(Code::UnsupportedOperator, span, format!("cannot delete an item of {of}"))
    }
}
