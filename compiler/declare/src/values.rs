use types::{FuncId, Type};

use crate::world::World;

impl World<'_> {
    pub fn loaded_result(&self, id: FuncId) -> Option<Type> {
        let func = self.func(id);
        let is_plain = func.decl.is_some() && func.scope.vars.is_empty() && func.around.is_empty();
        let is_own = func.scope.in_program() && func.home.is_none();
        func.result.clone().filter(|of| self.loading.is_some() && is_plain && is_own && !of.is_unknown())
    }
}
