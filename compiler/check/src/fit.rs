use types::syntax::diagnostics::Span;
use types::syntax::{self as ast, Name};
use types::{ClassId, ExprId, ExprKind, Type};

use crate::Checked;
use crate::context::FnCx;
use crate::world::World;

impl World<'_> {
    pub(crate) fn type_of(&self, id: ClassId) -> Type {
        crate::kinds::boxed(&self.own_type(id))
    }

    pub(crate) fn fits(&self, got: &Type, wanted: &Type) -> bool {
        if got == wanted || *got == Type::Never {
            return true;
        }
        match (got, wanted) {
            (Type::Union(all), _) => all.iter().all(|one| self.fits(one, wanted)),
            (_, Type::Union(all)) => all.iter().any(|one| self.fits(got, one)),
            _ => match (got.class(), wanted.class()) {
                (Some(class), Some(base)) => self.classes.is_below(class, base),
                _ => false,
            },
        }
    }
}

impl FnCx<'_, '_> {
    pub(crate) fn expected(&mut self, id: ast::ExprId, wanted: Option<&Type>) -> Checked<ExprId> {
        self.wanted = wanted.cloned();
        let made = self.expr(id);
        self.wanted = None;
        made
    }

    pub(crate) fn fitted(&mut self, made: ExprId, wanted: &Type) -> Option<ExprId> {
        let got = self.of(made);
        if got == *wanted {
            return Some(made);
        }
        if !self.world.fits(&got, wanted) {
            self.learn_from(made, wanted);
            return None;
        }
        let span = self.tree[made].span;
        if let (Type::Union(all), false) = (wanted, matches!(got, Type::Union(_))) {
            let member = all
                .iter()
                .find(|one| **one == got)
                .or_else(|| all.iter().find(|one| self.world.fits(&got, one)))?;
            let member = member.clone();
            let inner = self.fitted(made, &member)?;
            return Some(self.add(ExprKind::Into(inner), wanted.clone(), span));
        }
        Some(self.add(ExprKind::Into(made), wanted.clone(), span))
    }

    pub(crate) fn opened(&mut self, made: ExprId) -> ExprId {
        let (own, span) = (self.of(made), self.tree[made].span);
        let boxed = crate::kinds::boxed(&own);
        if own == boxed { made } else { self.add(ExprKind::Into(made), boxed, span) }
    }

    pub(crate) fn class_value(&self, name: &Name) -> Option<usize> {
        let is_local = self.names.contains_key(name) || self.stored.contains(name);
        if is_local { None } else { self.world.class_named(self.scope.unit, name) }
    }

    pub(crate) fn literal_int(&mut self, n: i64, span: Span) -> ExprId {
        self.add(ExprKind::Literal(ast::Literal::Int(n)), Type::Int, span)
    }
}
