use std::sync::Arc;
use types::Type;
use types::syntax::diagnostics::large;

use crate::world::World;

pub fn inside(of: &Type) -> &Type {
    of.lent().unwrap_or(of)
}

impl World<'_> {
    pub fn lented(&self, of: &Type) -> Type {
        if self.classes.is_shared(of) || self.classes.is_iterator(of) {
            return of.clone();
        }
        Type::Lent(Arc::new(of.clone()))
    }

    pub fn pointed(&self, of: &Type) -> Type {
        let of = inside(of);
        let all: Vec<&Type> = of.members().iter().filter(|one| **one != Type::None).collect();
        let is_one = matches!(all.as_slice(), [one] if one.lent().is_none() && self.lented(one) != **one);
        if is_one { Type::To(Arc::new(of.clone())) } else { self.lented(of) }
    }

    pub fn unlent_members(&self, of: &Type) -> Vec<Type> {
        inside(of).members().iter().map(|one| inside(one).clone()).collect()
    }

    pub fn unlent(&mut self, of: &Type) -> Type {
        if !self.classes.borrows(of) {
            return of.clone();
        }
        match of {
            Type::Lent(inner) | Type::To(inner) => self.unlent(inner),
            Type::Tuple(all) => Type::Tuple(all.iter().map(|one| self.unlent(one)).collect()),
            Type::Union(all) => Type::union(all.iter().map(|one| self.unlent(one)).collect::<Vec<_>>()),
            Type::Class(id, _) | Type::Bare(id, _) => {
                let info = &self.infos[large(id.0)];
                let (decl, args) = (info.decl, info.args.clone());
                let args = args.iter().map(|one| self.unlent(one)).collect();
                self.class_type(decl, args)
            }
            _ => of.clone(),
        }
    }
}
