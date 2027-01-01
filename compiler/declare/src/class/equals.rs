use types::syntax::diagnostics::large;
use types::{ClassId, Type};

use crate::kind::kinds::boxed;
use crate::world::World;

impl World<'_> {
    pub fn is_comparable(&self, class: ClassId) -> bool {
        self.infos[large(class.0)].data.is_some_and(|data| data.equals)
            || self.find_method(class, "__eq__").is_some()
    }

    pub fn compares_with(&self, class: ClassId) -> Type {
        let above = self.classes.lines_above(class);
        let top = above.into_iter().rfind(|one| self.is_comparable(*one)).unwrap_or(class);
        boxed(&self.own_type(top))
    }
}
