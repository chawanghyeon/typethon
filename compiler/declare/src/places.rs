use types::ClassId;

use crate::world::World;

impl World<'_> {
    pub fn is_property(&mut self, class: ClassId, name: &str) -> bool {
        self.method(class, name).is_some_and(|func| {
            let func = self.func(func);
            func.has(&self.units[func.scope.unit].module.exprs, "property")
        })
    }
}
