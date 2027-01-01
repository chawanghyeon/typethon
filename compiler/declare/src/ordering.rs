use types::Type;

use crate::world::World;

impl World<'_> {
    pub fn has_order(&self, of: &Type) -> bool {
        match of.plain() {
            Type::Int | Type::Float | Type::Bool | Type::Str | Type::Unknown | Type::Never => true,
            Type::Tuple(all) => all.iter().all(|one| self.has_order(one)),
            Type::Union(all) => all.iter().all(Type::is_number),
            Type::Lent(inner) | Type::To(inner) => self.has_order(inner),
            Type::Class(class, _) => {
                let held = ["list", "tuple"].iter().find_map(|name| self.args_as(of, name));
                let has = |name: &str| self.find_method(*class, name).is_some();
                match held {
                    Some(held) => held.iter().all(|one| self.has_order(one)),
                    None => {
                        !self.is_any(of) && (has("__lt__") || has("__gt__") || self.order_home(of).is_some())
                    }
                }
            }
            _ => false,
        }
    }
}
