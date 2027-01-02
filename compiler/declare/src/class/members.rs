use types::syntax::Name;
use types::syntax::diagnostics::large;
use types::{ClassId, Type};

use crate::name::names::classes;
use crate::world::World;

impl World<'_> {
    pub fn own_methods(&self, class: ClassId) -> Vec<Name> {
        let mut out: Vec<Name> = Vec::new();
        for at in self.lineage(self.infos[large(class.0)].decl) {
            let (decl, known) = (&self.class_decls[at], self.class_vars(at));
            let is_open = |name: &Name| {
                let vars =
                    decl.method(name).map_or_else(Vec::new, |(_, method, _)| self.vars_of(decl.unit, method));
                vars.iter().all(|var| known.contains(var))
            };
            let names = decl.method_names().into_iter().filter(|name| decl.in_program() && is_open(name));
            for name in names {
                if !out.contains(&name) {
                    out.push(name);
                }
            }
        }
        out.sort_by_key(|name| name.ends_with('='));
        out
    }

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
