use types::syntax::diagnostics::large;
use types::syntax::{self as ast};
use types::{FuncId, Type};

use crate::name::names::classes;
use crate::read::flow::each_expr;
use crate::world::{World, in_program};
use crate::{Checked, Failed};

pub const WRAP: &str = "__wrap__";

impl World<'_> {
    pub fn waits(&self, of: &Type) -> bool {
        matches!(self.iterated(of), Some((Type::None, _)))
    }

    pub fn waited_items(&self, of: &Type) -> Option<Type> {
        let class = of.class().filter(|_| self.classes.is_iterator(of))?;
        match self.infos[large(class.0)].args.as_slice() {
            [gives] => Some(gives.clone()),
            _ => None,
        }
    }

    pub(crate) fn async_iterator(&mut self, gives: Type) -> Checked<Type> {
        let decl = self.library_class(classes::ASYNC_GENERATOR).ok_or(Failed)?;
        Ok(self.class_type(decl, vec![gives]))
    }

    pub fn has_yield(&self, id: FuncId) -> bool {
        let func = self.func(id);
        let exprs = &self.units[func.scope.unit].module.exprs;
        let mut found = false;
        each_expr(exprs, func.body, &mut |id| {
            found |= matches!(exprs[id].kind, ast::ExprKind::Yield(_) | ast::ExprKind::YieldFrom(_));
        });
        found
    }

    pub fn takes_wait(&self, unit: usize, annotation: ast::ExprId) -> bool {
        let exprs = &self.units[unit].module.exprs;
        let inside = match &exprs[annotation].kind {
            ast::ExprKind::Subscript(_, inside) => *inside,
            _ => return false,
        };
        let ast::ExprKind::Subscript(of, parts) = &exprs[inside].kind else {
            return false;
        };
        let gives = match &exprs[*parts].kind {
            ast::ExprKind::Tuple(parts) => parts.first(),
            _ => None,
        };
        !in_program(unit)
            && exprs[*of].name().is_some_and(|name| **name == *classes::GENERATOR)
            && gives
                .is_some_and(|gives| matches!(exprs[*gives].kind, ast::ExprKind::Literal(ast::Literal::None)))
    }

    pub fn wrapper(&self, unit: usize, annotation: ast::ExprId) -> Option<usize> {
        let exprs = &self.units[unit].module.exprs;
        let of = match &exprs[annotation].kind {
            ast::ExprKind::Subscript(of, _) => *of,
            _ => return None,
        };
        let decl = self.class_decl(unit, of).filter(|_| !in_program(unit))?;
        self.class_decls[decl].method(WRAP).is_some().then_some(decl)
    }
}
