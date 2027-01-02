use resolve::Bound;
use types::syntax::{self as ast, Name};

use crate::world::World;

impl World<'_> {
    pub fn module_at(&self, unit: usize, id: ast::ExprId) -> Option<usize> {
        self.modules.get(&self.module_read(unit, id)?).copied()
    }

    fn module_read(&self, unit: usize, id: ast::ExprId) -> Option<Name> {
        let bound = match &self.units[unit].module.exprs[id].kind {
            ast::ExprKind::Name(name) => self.bound(unit, name),
            ast::ExprKind::Attribute(of, name) => {
                let home = self.module_read(unit, *of)?;
                let inner = format!("{home}.{name}");
                let starts = |known: &Name| {
                    known.strip_prefix(&*inner).is_some_and(|rest| rest.is_empty() || rest.starts_with('.'))
                };
                if self.modules.keys().any(starts) {
                    return Some(inner.into());
                }
                self.member(*self.modules.get(&home)?, name)
            }
            _ => None,
        };
        match bound?.1 {
            Bound::Module(module) => Some(module),
            _ => None,
        }
    }

    pub(crate) fn module_from(&self, bound: &Bound) -> Option<Name> {
        let Bound::From(module, what) = bound else { return None };
        let inner = Name::from(format!("{module}.{what}"));
        self.modules.contains_key(&inner).then_some(inner)
    }
}
