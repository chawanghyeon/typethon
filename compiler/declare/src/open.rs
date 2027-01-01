use types::Type;
use types::syntax::diagnostics::large;

use crate::world::World;

impl World<'_> {
    pub fn is_open_type(&self, of: &Type) -> bool {
        match of {
            Type::Tuple(all) | Type::Union(all) => all.iter().any(|one| self.is_open_type(one)),
            _ => of.class().is_some_and(|id| {
                let args = &self.infos[large(id.0)].args;
                args.iter().any(|arg| arg.is_unknown() || self.is_open_type(arg))
            }),
        }
    }

    pub fn like(&self, of: &Type, wanted: &Type) -> Option<Type> {
        let info = |of: &Type| of.class().map(|id| &self.infos[large(id.0)]);
        let own = info(of)?;
        let mut found =
            wanted.members().iter().filter(|one| info(one).is_some_and(|one| one.decl == own.decl));
        found.find(|kind| *kind != of && self.is_closer(kind, of)).cloned()
    }

    pub fn joined_rows(&self, one: &Type, other: &Type) -> Option<Type> {
        match (one, other) {
            (Type::Tuple(_), Type::Tuple(_)) => self.joined_parts(one, other),
            (Type::None, of) | (of, Type::None) if *of != Type::None && !self.is_open_type(of) => {
                Some(Type::union([of.clone(), Type::None]))
            }
            _ => (one == other).then(|| one.clone()),
        }
    }

    pub fn is_apart(&self, known: &[Type], new: &[Type]) -> bool {
        let is_settled = |of: &&Type| !of.is_unknown() && !self.is_open_type(of);
        known.iter().all(|one| is_settled(&one))
            && known.iter().zip(new).any(|(one, other)| !self.fits(one, other))
    }

    pub(crate) fn joined_parts(&self, one: &Type, other: &Type) -> Option<Type> {
        let has_none = [one, other].iter().any(|of| of.members().contains(&Type::None));
        match (one, other) {
            _ if self.fits(other, one) => Some(one.clone()),
            _ if self.fits(one, other) => Some(other.clone()),
            (Type::Tuple(all), Type::Tuple(more)) if all.len() == more.len() => {
                let parts = all.iter().zip(more.iter()).map(|(one, other)| self.joined_parts(one, other));
                Some(Type::Tuple(parts.collect::<Option<_>>()?))
            }
            _ => has_none.then(|| Type::union([one.clone(), other.clone()])),
        }
    }

    pub fn is_closer(&self, new: &Type, old: &Type) -> bool {
        if old.is_unknown() || new == old || !self.is_open_type(new) {
            return true;
        }
        let args = |of: &Type| of.class().map(|id| self.infos[large(id.0)].args.clone()).unwrap_or_default();
        let (new, old) = (args(new), args(old));
        new.len() == old.len()
            && new
                .iter()
                .zip(&old)
                .all(|(new, old)| if new.is_unknown() { old.is_unknown() } else { self.is_closer(new, old) })
    }
}
