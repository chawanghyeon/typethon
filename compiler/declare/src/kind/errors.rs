use types::Type;

use crate::world::World;
use crate::{Checked, Failed};

pub const BASE: &str = "BaseException";

impl World<'_> {
    pub fn error_type(&mut self) -> Checked<Type> {
        let decl = self.library_class(BASE).ok_or(Failed)?;
        Ok(self.class_type(decl, Vec::new()))
    }
}
