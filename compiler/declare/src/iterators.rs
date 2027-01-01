use types::FuncId;
use types::syntax::{self as ast, ExprKind as Ast, StmtKind as AstStmt};

use crate::world::World;

pub const NEXT: &str = "__next__";

pub const NEXT_WAIT: &str = "__anext__";

impl World<'_> {
    pub fn gives_itself(&self, id: FuncId) -> bool {
        let func = self.func(id);
        let exprs = &self.units[func.scope.unit].module.exprs;
        let own = func.decl.and_then(|decl| decl.params.first()).map(|param| &param.name);
        let is_own = |id: ast::ExprId| matches!(&exprs[id].kind, Ast::Name(name) if Some(name) == own);
        let returns = matches!(func.body.last().map(|stmt| &stmt.kind),
            Some(AstStmt::Return(Some(value))) if is_own(*value));
        if let "__enter__" | "__aenter__" = &*func.name {
            return returns;
        }
        let next = match &*func.name {
            "__iter__" => NEXT,
            "__aiter__" => NEXT_WAIT,
            _ => return false,
        };
        returns
            && func.home.is_some_and(|home| {
                let lineage = self.lineage(home);
                lineage.into_iter().any(|decl| self.class_decls[decl].method(next).is_some())
            })
    }
}
