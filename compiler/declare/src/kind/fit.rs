use types::syntax::diagnostics::large;
use types::{ClassId, Type};

use crate::name::names::classes;
use crate::world::World;

impl World<'_> {
    pub fn type_of(&self, id: ClassId) -> Type {
        crate::kind::kinds::boxed(&self.own_type(id))
    }

    pub fn many_of(&self, of: &Type) -> Option<Type> {
        let class = of.class()?;
        let info = &self.infos[large(class.0)];
        let is_many = self.library_class(classes::TUPLE) == Some(info.decl);
        info.args.first().filter(|_| is_many).cloned()
    }

    pub fn fits(&self, got: &Type, wanted: &Type) -> bool {
        if got == wanted || *got == Type::Never {
            return true;
        }
        if let Some(wanted) = wanted.lent() {
            return self.fits(crate::func::lent::inside(got), wanted);
        }
        if let Type::Part(part) = got {
            return self.part_fits((got, &part.of), wanted);
        }
        if wanted.class().is_none() && self.passes_for(got).is_some_and(|of| self.fits(&of, wanted)) {
            return true;
        }
        (self.is_any(wanted) && self.goes_into_any(got)) || self.fits_by_kind(got, wanted)
    }

    fn part_fits(&self, (got, plain): (&Type, &Type), wanted: &Type) -> bool {
        match wanted {
            Type::Part(_) => got.is_part_of(wanted),
            _ => self.fits(plain, wanted) || wanted.is_union_of(|one| self.fits(got, one)),
        }
    }

    fn fits_by_kind(&self, got: &Type, wanted: &Type) -> bool {
        match (got, wanted) {
            (Type::Lent(_) | Type::To(_), _) => wanted.members().contains(got),
            (Type::Union(all), _) => all.iter().all(|one| self.fits(one, wanted)),
            (_, Type::Union(all)) => all.iter().any(|one| self.fits(got, one)),
            (Type::Tuple(all), Type::Class(..) | Type::Bare(..)) => {
                self.many_of(wanted).is_some_and(|of| all.iter().all(|one| self.fits(one, &of)))
            }
            _ => {
                let base = wanted.class().filter(|_| !matches!(wanted, Type::Bare(..)));
                got.class().zip(base).is_some_and(|(class, base)| self.classes.is_below(class, base))
            }
        }
    }
}
