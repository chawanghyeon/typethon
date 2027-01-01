use crate::kind::{ClassId, Classes};
use crate::syntax::diagnostics::small;

impl Classes {
    pub fn direct(&self, class: ClassId) -> Vec<ClassId> {
        self[class].base.into_iter().chain(self[class].mixes.iter().copied()).collect()
    }

    pub fn lines_above(&self, class: ClassId) -> Vec<ClassId> {
        let (mut found, mut at) = (vec![class], 0);
        while let Some(one) = found.get(at).copied() {
            let new: Vec<ClassId> = self.direct(one).into_iter().filter(|one| !found.contains(one)).collect();
            found.extend(new);
            at += 1;
        }
        found
    }

    pub fn tests_of(&self, class: ClassId) -> Vec<ClassId> {
        let ids = (0..self.0.len()).map(|at| ClassId(small(at)));
        let starts = |one: &ClassId| {
            *one == class
                || (self.is_below(*one, class)
                    && !self[*one].base.is_some_and(|base| self.is_below(base, class)))
        };
        if self[class].is_mixed { ids.filter(starts).collect() } else { vec![class] }
    }

    pub fn is_spread(&self, class: ClassId) -> bool {
        self[class].is_protocol || self[class].is_mixed
    }

    pub fn is_below(&self, class: ClassId, base: ClassId) -> bool {
        let mut at = Some(class);
        while let Some(one) = at {
            let own = &self[one];
            if one == base
                || own.fits.contains(&base)
                || own.mixes.iter().any(|mix| self.is_below(*mix, base))
            {
                return true;
            }
            at = own.base;
        }
        false
    }
}
