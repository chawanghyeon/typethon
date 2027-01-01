use types::syntax::diagnostics::large;
use types::{ClassId, Field, Type};

use crate::world::World;

impl World<'_> {
    pub fn record_fields(&self, of: &Type) -> Option<&[Field]> {
        let class = of.class()?;
        let data = self.infos[large(class.0)].data.filter(|data| data.is_record);
        data.map(|_| self.classes[class].fields.as_slice())
    }

    pub fn may_be_equal(&self, a: &Type, b: &Type) -> bool {
        let plain = |of: &Type| self.stands_for(of).unwrap_or_else(|| of.clone());
        let is_number = |of: &Type| matches!(of, Type::Int | Type::Float | Type::Bool);
        if a == b || is_number(&plain(a)) && is_number(&plain(b)) {
            return true;
        }
        if let (Some(all), Some(others)) = (self.sides_of(a), self.sides_of(b)) {
            let mut pairs = all.iter().zip(&others);
            return all.len() == others.len() && pairs.all(|(one, other)| self.may_be_equal(one, other));
        }
        let is_union = [a, b].iter().any(|of| matches!(of, Type::Union(_)));
        let mut pairs = a.members().iter().flat_map(|one| b.members().iter().map(move |other| (one, other)));
        plain(a) == plain(b) || is_union && pairs.any(|(one, other)| self.may_be_equal(one, other))
    }

    pub(crate) fn share_record(&mut self, class: ClassId) {
        let is_record = self.infos[large(class.0)].data.is_some_and(|data| data.is_record);
        let is_shared = self.classes[class].fields.iter().all(|field| self.classes.is_shared(&field.kind));
        self.classes.0[large(class.0)].is_shared |= is_record && is_shared;
    }

    pub fn sides_of(&self, of: &Type) -> Option<Vec<Type>> {
        match of {
            Type::Tuple(all) => Some(all.to_vec()),
            _ => self.record_fields(of).map(|fields| fields.iter().map(|field| field.kind.clone()).collect()),
        }
    }
}
