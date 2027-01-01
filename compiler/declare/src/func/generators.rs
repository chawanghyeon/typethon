use types::Type;
use types::syntax::diagnostics::{Code, Fix, Span, large};

use crate::name::names::classes;
use crate::world::World;
use crate::{Checked, Failed};

const PIN: &str = "an iterator stays in the variable or loop its generator call made, so it never moves once it has started";

impl World<'_> {
    pub fn iterated(&self, of: &Type) -> Option<(Type, Type)> {
        let class = of.class().filter(|_| self.classes.is_iterator(of))?;
        match self.infos[large(class.0)].args.as_slice() {
            [gives, result] => Some((gives.clone(), result.clone())),
            _ => None,
        }
    }

    pub fn iterator(&mut self, gives: Type, result: Type) -> Checked<Type> {
        let decl = self.library_class(classes::GENERATOR).ok_or(Failed)?;
        Ok(self.class_type(decl, vec![gives, result]))
    }

    pub fn pinned<T>(&mut self, span: Span, text: &str) -> Checked<T> {
        self.error_with(Code::PinnedIterator, span, text, Fix::help(PIN));
        Err(Failed)
    }
}
