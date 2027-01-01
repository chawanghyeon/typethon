use types::syntax::diagnostics::large;
use types::syntax::{Name, StmtKind as Written};
use types::{ClassId, Type};

use crate::world::World;

impl World<'_> {
    pub fn data_home(&self, of: &Type) -> Option<ClassId> {
        let mut at = of.class();
        while let Some(class) = at {
            if let Some(data) = self.infos[large(class.0)].data {
                return (!data.is_record).then_some(class);
            }
            at = self.classes[class].base;
        }
        None
    }

    pub fn order_home(&self, of: &Type) -> Option<ClassId> {
        let orders = |class: &ClassId| self.infos[large(class.0)].data.is_some_and(|data| data.orders);
        self.classes.lines_above(of.class()?).into_iter().find(orders)
    }

    pub fn never_ordered(&self, of: &Type, how: &str) -> bool {
        let has = |name: &str| of.class().is_some_and(|class| self.find_method(class, name).is_some());
        self.order_home(of).is_none() && has("__lt__") && !has(how) && !has("__ge__")
    }

    pub fn told_in_body(&self, class: ClassId) -> Vec<Name> {
        let mut found: Vec<Name> = Vec::new();
        for home in self.lineage(self.infos[large(class.0)].decl).into_iter().rev() {
            let class = &self.class_decls[home];
            let exprs = &self.units[class.unit].module.exprs;
            for stmt in class.decl.body.iter().filter(|_| !class.decl.decorators.is_empty()) {
                if let Written::Annotated { target, .. } = &stmt.kind
                    && let Some(name) = exprs[*target].name().filter(|name| !found.contains(name))
                {
                    found.push(name.clone());
                }
            }
        }
        found
    }
}
