use types::syntax::diagnostics::large;
use types::{FuncId, Type};

use resolve::Bound;

use crate::name::names::classes;
use crate::world::World;
use crate::{Checked, Failed};

pub const ANY: &str = "Any";

impl World<'_> {
    pub fn any_type(&mut self) -> Checked<Type> {
        let decl = self.library_class(ANY).ok_or(Failed)?;
        Ok(self.class_type(decl, Vec::new()))
    }

    pub fn args_as(&self, of: &Type, name: &str) -> Option<&[Type]> {
        let info = &self.infos[large(of.class()?.0)];
        (self.library_class(name) == Some(info.decl)).then_some(info.args.as_slice())
    }

    pub fn is_any(&self, of: &Type) -> bool {
        self.args_as(of, ANY).is_some()
    }

    pub fn goes_into_any(&self, of: &Type) -> bool {
        match of {
            Type::None | Type::Bool | Type::Int | Type::Float | Type::Str => true,
            Type::Tuple(all) | Type::Union(all) => all.iter().all(|one| self.goes_into_any(one)),
            Type::Lent(inner) | Type::To(inner) => self.goes_into_any(inner),
            _ if self.is_any(of) => true,
            _ => match (
                self.args_as(of, classes::LIST),
                self.args_as(of, classes::TUPLE),
                self.args_as(of, classes::DICT),
            ) {
                (Some([item]), _, _) | (_, Some([item]), _) | (_, _, Some([Type::Str, item])) => {
                    self.goes_into_any(item)
                }
                _ => self.stands_for(of).is_some_and(|plain| self.goes_into_any(&plain)),
            },
        }
    }

    fn args_within(&self, of: &Type, name: &str) -> Option<&[Type]> {
        let wanted = self.library_class(name)?;
        let mut next = of.class();
        while let Some(class) = next {
            let info = &self.infos[large(class.0)];
            if info.decl == wanted {
                return Some(&info.args);
            }
            next = info.apart.or(self.classes[class].base);
        }
        None
    }

    pub(super) fn beyond_json(&self, of: &Type) -> Type {
        if self.goes_into_any(of) {
            return Type::union([]);
        }
        let inside = |all: &[Type]| Type::union(all.iter().map(|one| self.beyond_json(one)));
        if let Type::Tuple(all) | Type::Union(all) = of {
            return inside(all);
        }
        if let Type::Lent(inner) | Type::To(inner) = of {
            return self.beyond_json(inner);
        }
        if let Some(fields) = self.record_fields(of) {
            return Type::union(fields.iter().map(|field| self.beyond_json(&field.kind)));
        }
        if let Some(keyed) = self.keyed(of) {
            return Type::union((1..keyed.fields.len()).map(|at| self.beyond_json(&keyed.known(at))));
        }
        let many = [classes::LIST, classes::TUPLE, classes::DICT];
        match many.iter().find_map(|name| self.args_within(of, name)).and_then(<[Type]>::last) {
            Some(item) => self.beyond_json(item),
            None => of.clone(),
        }
    }

    pub fn typed_twin(&mut self, func: FuncId, wanted: &Type) -> Option<FuncId> {
        let known = self.func(func);
        if known.scope.in_program() || known.home.is_some() {
            return None;
        }
        let (unit, name) = (known.scope.unit, format!("{}__typed", known.name));
        let args = known.scope.vars.iter().map(|(_, kind)| kind.clone());
        let args = std::iter::once(wanted.clone()).chain(args).collect();
        let Some(Bound::Function(at)) = self.units[unit].found.bound(&name).cloned() else {
            return None;
        };
        self.instance(unit, at, args).ok()
    }

    pub fn one_of(&mut self, all: [Type; 2]) -> Type {
        match all.iter().find(|one| self.is_any(one)) {
            Some(any) if all.iter().all(|one| self.goes_into_any(one)) => any.clone(),
            _ => Type::union(all),
        }
    }

    pub fn holds_any(&mut self, name: &str) -> Checked<Type> {
        let any = self.any_type()?;
        let decl = self.library_class(name).ok_or(Failed)?;
        let args = if name == "dict" { vec![Type::Str, any] } else { vec![any] };
        Ok(self.class_type(decl, args))
    }

    pub fn title(&self, of: &Type) -> String {
        match (of, self.args_as(of, classes::DICT)) {
            (_, Some([key, item])) => format!("dict[{},{}]", self.title(key), self.title(item)),
            (Type::Union(all), _) => {
                let some: Vec<String> =
                    all.iter().filter(|one| **one != Type::None).map(|one| self.title(one)).collect();
                let whole = if some.len() > 1 { format!("union[{}]", some.join(",")) } else { some.concat() };
                if some.len() < all.len() { format!("nullable[{whole}]") } else { whole }
            }
            _ => of.to_string(),
        }
    }
}
