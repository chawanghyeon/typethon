use types::syntax::diagnostics::{large, small};
use types::{ExprId, ExprKind, Hold, LocalId, Type};

use crate::Root;
use crate::build::Builder;
use crate::state::{Effect, of_end, of_step};

impl Builder<'_> {
    pub(crate) fn owners(&self, params: usize) -> Vec<LocalId> {
        let mut found: Vec<LocalId> = (params..self.locals.len())
            .map(|at| LocalId(small(at)))
            .filter(|local| self.locals[large(local.0)].hold == Hold::Ref && self.is_given_owned(*local))
            .collect();
        let mut moved = Vec::new();
        let mut visit = |effect: Effect| {
            if let Effect::Move(place) = effect
                && let Root::Local(local) = place.root
            {
                moved.push(local);
            }
        };
        for block in &self.blocks {
            block.steps.iter().for_each(|step| of_step(&step.kind, &mut visit));
            of_end(&block.end, &mut visit);
        }
        found.retain(|local| moved.contains(local));
        found
    }

    fn is_given_owned(&self, local: LocalId) -> bool {
        let mut given = self.referred.iter().filter(|(into, _)| *into == local).peekable();
        given.peek().is_some() && given.all(|(_, value)| self.is_owned(*value))
    }

    pub(crate) fn is_owned(&self, id: ExprId) -> bool {
        match &self.tree[id].kind {
            ExprKind::Local(local) => self.locals[large(local.0)].hold == Hold::Own,
            ExprKind::Member(of) => !matches!(self.tree[*of].of, Type::Lent(_)) && self.is_owned(*of),
            ExprKind::Choice(_, then, other) => self.is_owned(*then) && self.is_owned(*other),
            ExprKind::Block(_, value) | ExprKind::Set(_, _, value) | ExprKind::Into(value) => {
                self.is_owned(*value)
            }
            ExprKind::Global(_) | ExprKind::Field(..) => false,
            ExprKind::Call(func, _) | ExprKind::Virtual(func, _) => !self.lending(*func),
            _ => true,
        }
    }
}
