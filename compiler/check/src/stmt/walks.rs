use types::syntax::diagnostics::Span;
use types::syntax::{self as ast, ExprKind as AstKind, Name, StmtKind as Ast};
use types::{ExprKind, Hold, LocalId, Mode, Stmt, Type};

use crate::context::FnCx;

fn starts_at(exprs: &ast::Exprs, id: ast::ExprId, name: &Name) -> bool {
    match &exprs[id].kind {
        AstKind::Name(read) => read == name,
        AstKind::Attribute(of, _) | AstKind::Subscript(of, _) => starts_at(exprs, *of, name),
        _ => false,
    }
}

impl FnCx<'_, '_> {
    pub(crate) fn is_walked(&self, name: &Name) -> bool {
        let (exprs, mut walks, mut other) = (self.exprs, 0, 0);
        declare::read::flow::each_stmt(self.body, &mut |stmt| {
            let (targets, value) = match &stmt.kind {
                Ast::Assign(targets, value) => (targets.clone(), Some(*value)),
                Ast::For { target, .. } | Ast::Augmented(target, ..) => (vec![*target], None),
                Ast::Annotated { target, .. } => (vec![*target], None),
                _ => return,
            };
            let mut given = std::collections::BTreeSet::new();
            targets.iter().for_each(|target| declare::read::given::names_in(exprs, *target, &mut given));
            if given.contains(name) {
                let is_part = targets.len() == 1
                    && value.is_some_and(|value| {
                        !matches!(exprs[value].kind, AstKind::Name(_)) && starts_at(exprs, value, name)
                    });
                if is_part { walks += 1 } else { other += 1 }
            }
        });
        walks > 0 && other == 0
    }

    pub(crate) fn walker(&mut self, param: (&Name, &Type, Mode), from: LocalId, span: Span) {
        let (name, kind, mode) = param;
        if mode == Mode::Keep || self.world.classes.is_shared(kind) || !self.stored.contains(name) {
            return;
        }
        if !self.is_walked(name) {
            return;
        }
        let value = self.add(ExprKind::Local(from), kind.clone(), span);
        let into = self.held(name, kind.clone(), span, Hold::Ref);
        let Ok(kind) = self.kept_in(into, value) else {
            return;
        };
        self.names.insert(name.clone(), into);
        self.before.push(Stmt { kind, span });
    }
}
