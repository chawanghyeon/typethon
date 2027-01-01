use types::syntax::diagnostics::{Edit, Fix, large};
use types::syntax::{ExprId as AstId, ExprKind as Ast, Literal, StmtKind};
use types::{ExprId, ExprKind, Type};

use crate::context::FnCx;
use declare::read::flow::each_stmt;
use declare::world::PROGRAM;

impl FnCx<'_, '_> {
    pub(crate) fn field_as_float(&self, place: ExprId) -> Option<Fix> {
        let ExprKind::Field(of, at) = self.tree[place].kind else {
            return None;
        };
        let held = self.of(of);
        let class = held.lent().unwrap_or(&held).class()?;
        let decl = self.world.infos[large(class.0)].decl;
        let name = &self.world.classes[class].fields.get(at)?.name;
        let mut found = None;
        for one in
            self.world.lineage(decl).into_iter().filter(|one| self.world.class_decls[*one].in_program())
        {
            let exprs = &self.world.units[PROGRAM].module.exprs;
            each_stmt(&self.world.class_decls[one].decl.body, &mut |stmt| {
                let bodies = match &stmt.kind {
                    StmtKind::Function(of) => of.body.as_slice(),
                    _ => std::slice::from_ref(stmt),
                };
                each_stmt(bodies, &mut |stmt| {
                    if let StmtKind::Annotated { target, annotation, value } = &stmt.kind
                        && matches!(&exprs[*target].kind, Ast::Name(one) | Ast::Attribute(_, one) if one == name)
                    {
                        found = found.or(Some((*annotation, *value)));
                    }
                });
            });
        }
        let (annotation, value) = found?;
        let exprs = &self.world.units[PROGRAM].module.exprs;
        if self.world.text(0, annotation) != Type::Int.to_string() {
            return None;
        }
        let float = Type::Float.to_string();
        let start = value.map(|value| Edit { span: exprs[value].span, text: self.start_text(value) });
        let edits = [Edit { span: exprs[annotation].span, text: float }].into_iter().chain(start).collect();
        Some(Fix::unsafe_one(format!("make the field `{name}` a float from its start"), edits))
    }

    fn start_text(&self, value: AstId) -> String {
        match &self.world.units[PROGRAM].module.exprs[value].kind {
            Ast::Literal(Literal::Int(n)) => format!("{n}.0"),
            _ => format!("float({})", self.world.text(0, value)),
        }
    }
}
