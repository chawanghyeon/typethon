use types::FuncId;
use types::syntax::Function;
use types::syntax::diagnostics::{Span, large};

use crate::func::funcs::Key;
use crate::world::World;

#[derive(Clone)]
pub struct Nested<'a> {
    pub decl: &'a Function,
    pub span: Span,
    pub owner: FuncId,
}

impl World<'_> {
    pub fn forget_nested(&mut self, owner: FuncId) {
        let is_of = |key: &Key| {
            matches!(key, Key::Nested { owner: of, .. } | Key::Adapter { owner: of, .. }
                | Key::Stepped { owner: of, .. } if *of == owner)
        };
        let gone: Vec<(Key, FuncId)> = self.made.iter().map(|(key, id)| (key.clone(), *id)).collect();
        let gone: Vec<(Key, FuncId)> = gone.into_iter().filter(|(key, _)| is_of(key)).collect();
        for (key, _) in &gone {
            if let Key::Adapter { class, .. } = key {
                self.classes.0[large(class.0)].base = None;
            }
        }
        let gone: Vec<FuncId> = gone.into_iter().map(|(_, id)| id).collect();
        self.made.retain(|_, id| !gone.contains(id));
        self.done.retain(|done| !gone.contains(&done.id));
        gone.into_iter().for_each(|id| self.forget_nested(id));
    }
}
