use types::{ExprId, ExprKind, Type};

use crate::context::FnCx;

impl FnCx<'_, '_> {
    pub(super) fn turned_parts(&mut self, made: ExprId, wanted: &Type) -> Option<ExprId> {
        let (Type::Tuple(all), Type::Tuple(own)) = (wanted, self.of(made)) else {
            return None;
        };
        if own.len() != all.len() {
            return None;
        }
        let span = self.tree[made].span;
        let ExprKind::Make(parts) = &self.tree[made].kind else {
            return self.widened_parts(made, (&own, all), wanted);
        };
        let parts: Option<Vec<ExprId>> =
            parts.clone().into_iter().zip(all.iter()).map(|(part, of)| self.fitted(part, of)).collect();
        Some(self.add(ExprKind::Make(parts?), wanted.clone(), span))
    }

    fn widened_parts(
        &mut self,
        made: ExprId,
        (own, all): (&[Type], &[Type]),
        wanted: &Type,
    ) -> Option<ExprId> {
        if !self.world.classes.is_shared(&self.of(made)) {
            return None;
        }
        let span = self.tree[made].span;
        let (local, read) = self.lent(made);
        let mut parts = Vec::new();
        for (at, (kind, of)) in own.iter().zip(all).enumerate() {
            let part = self.add(ExprKind::Field(read, at), kind.clone(), span);
            parts.push(self.fitted(part, of)?);
        }
        let starts = vec![self.starts(local, made)];
        let whole = self.add(ExprKind::Make(parts), wanted.clone(), span);
        Some(self.blocked(starts, whole, span))
    }

    pub(super) fn turned_member(&mut self, made: ExprId, wanted: &Type) -> Option<ExprId> {
        let Type::Tuple(parts) = self.of(made) else { return None };
        let takes = |one: &&Type| matches!(one, Type::Tuple(all) if all.len() == parts.len());
        let members = wanted.is_union_of(|one| takes(&one)).then(|| wanted.members().iter().filter(takes))?;
        let inner = members.cloned().collect::<Vec<_>>().iter().find_map(|one| self.fitted(made, one))?;
        let span = self.tree[made].span;
        Some(self.add(ExprKind::Into(inner), wanted.clone(), span))
    }
}
