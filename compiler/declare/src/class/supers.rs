use types::ClassId;
use types::syntax::diagnostics::large;
use types::syntax::{self as ast, StmtKind as Ast};

use crate::name::names::classes;
use crate::world::World;

pub fn starts_above(exprs: &ast::Exprs, stmt: &ast::Stmt) -> bool {
    let Ast::Expr(id) = &stmt.kind else {
        return false;
    };
    let called = |id: ast::ExprId| match &exprs[id].kind {
        ast::ExprKind::Call(call) => Some(call.callee),
        _ => None,
    };
    match called(*id).map(|callee| &exprs[callee].kind) {
        Some(ast::ExprKind::Attribute(of, name)) => {
            let is_super = |callee: ast::ExprId| matches!(&exprs[callee].kind, ast::ExprKind::Name(n) if &**n == "super");
            let is_named = matches!(&exprs[*of].kind, ast::ExprKind::Name(_));
            &**name == "__init__" && (is_named || called(*of).is_some_and(is_super))
        }
        _ => false,
    }
}

impl World<'_> {
    pub fn is_told(&self, class: ClassId) -> bool {
        let Some(base) = self.library_class(classes::BASE_EXCEPTION) else {
            return false;
        };
        let Some((home, _)) = self.find_method(class, "__init__").filter(|(home, _)| *home != base) else {
            return false;
        };
        let decl = &self.class_decls[home];
        let Some((_, init, _)) = decl.method("__init__").filter(|_| self.lineage(home).contains(&base))
        else {
            return false;
        };
        let mut at = Some(class);
        while let Some(id) = at.filter(|id| self.infos[large(id.0)].decl != home) {
            at = self.classes[id].base;
        }
        let above = at.and_then(|id| self.classes[id].base);
        let exprs = &self.units[decl.unit].module.exprs;
        !init.body.iter().any(|stmt| starts_above(exprs, stmt))
            || above.is_some_and(|above| self.is_told(above))
    }
}
