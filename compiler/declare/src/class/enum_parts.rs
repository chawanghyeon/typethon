use types::syntax::diagnostics::{Code, Span};
use types::syntax::{self as ast, ExprKind as Ast, StmtKind as Written};

use crate::class::bases::Decl;
use crate::world::World;

pub fn stored(exprs: &ast::Exprs, stmt: &ast::Stmt) -> Option<(ast::Name, ast::ExprId)> {
    let (target, value) = match &stmt.kind {
        Written::Assign(targets, value) => (*targets.first()?, *value),
        Written::Annotated { target, value: Some(value), .. } => (*target, *value),
        _ => return None,
    };
    match &exprs[target].kind {
        Ast::Attribute(_, name) => Some((name.clone(), value)),
        _ => None,
    }
}

impl World<'_> {
    pub(super) fn told_filled(&mut self, of: &Decl, init: &ast::Function, span: Span) {
        let is_plain =
            |param: &ast::Param| matches!(param.passing, ast::Passing::Position | ast::Passing::Either);
        if init.params.is_empty() || !init.params.iter().all(is_plain) {
            let text = "the `__init__` of an enum takes `self` and plain parameters";
            return self.error(Code::InvalidClassDefinition, span, text);
        }
        for stmt in &init.body {
            let part = stored(of.exprs, stmt).filter(|(_, value)| {
                matches!(&of.exprs[*value].kind, Ast::Name(name)
                    if init.params.iter().skip(1).any(|param| param.name == *name))
            });
            let text = match part {
                None => "the `__init__` of an enum holds `self.field = parameter`".to_owned(),
                Some((name, _))
                    if &*name != "_value_"
                        && (name.starts_with('_') || matches!(&*name, "name" | "value")) =>
                {
                    format!("`{name}` is not a field name an enum can use")
                }
                Some(_) => continue,
            };
            return self.error(Code::InvalidClassDefinition, stmt.span, text);
        }
        self.told_counts(of, init);
    }

    fn told_counts(&mut self, of: &Decl, init: &ast::Function) {
        let most = init.params.len() - 1;
        let least = init.params.iter().skip(1).filter(|param| param.default.is_none()).count();
        for (_, value, _) in of.decl.assigned(of.exprs) {
            let given = match &of.exprs[value].kind {
                Ast::Tuple(all) => all.len(),
                _ => 1,
            };
            let how = match (given > most, given < least) {
                (true, _) => "more",
                (_, true) => "fewer",
                _ => continue,
            };
            let text = format!("the member has {how} values than `__init__` takes");
            return self.error(Code::InvalidClassDefinition, of.exprs[value].span, text);
        }
    }
}
