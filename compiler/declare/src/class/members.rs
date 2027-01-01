use types::Type;

use crate::name::names::classes;
use crate::world::World;

impl World<'_> {
    pub fn is_shared_item(&self, of: &Type) -> bool {
        self.args_as(of, classes::LIST)
            .is_some_and(|args| args.iter().all(|item| self.classes.is_shared(item)))
    }

    fn is_looser(&self, name: &str, got: &Type, wanted: &Type) -> bool {
        let (Some(got), Some(wanted)) = (self.args_as(got, name), self.args_as(wanted, name)) else {
            return false;
        };
        let (Some((item, keys)), Some((looser, known))) = (got.split_last(), wanted.split_last()) else {
            return false;
        };
        let is_it = self.is_any(looser) && !self.is_any(item) && self.goes_into_any(item);
        keys == known && (is_it || self.loosens(item, looser))
    }

    pub fn loosens(&self, got: &Type, wanted: &Type) -> bool {
        match (got, wanted) {
            (Type::Union(all), _) => {
                let fits = |one: &Type| self.fits(one, wanted) || self.loosens(one, wanted);
                all.iter().any(|one| self.loosens(one, wanted)) && all.iter().all(fits)
            }
            (_, Type::Union(all)) => all.iter().any(|one| self.loosens(got, one)),
            _ => ["list", "dict"].iter().any(|name| self.is_looser(name, got, wanted)),
        }
    }
}
