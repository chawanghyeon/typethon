use types::syntax::diagnostics::large;
use types::syntax::{ExprKind, Literal, Name};
use types::{ClassId, Field, Type};

use crate::name::names::{classes, methods};
use crate::world::World;

impl World<'_> {
    pub fn record_fields(&self, of: &Type) -> Option<&[Field]> {
        let class = of.class()?;
        let data = self.infos[large(class.0)].data.filter(|data| data.is_record);
        data.map(|_| self.classes[class].fields.as_slice())
    }

    pub fn may_be_equal(&self, a: &Type, b: &Type) -> bool {
        let plain = |of: &Type| self.stands_for(of).unwrap_or_else(|| of.clone());
        let is_number = |of: &Type| matches!(of, Type::Int | Type::Float | Type::Bool);
        if a == b || is_number(&plain(a)) && is_number(&plain(b)) {
            return true;
        }
        if let (Some(all), Some(others)) = (self.sides_of(a), self.sides_of(b)) {
            let mut pairs = all.iter().zip(&others);
            return all.len() == others.len() && pairs.all(|(one, other)| self.may_be_equal(one, other));
        }
        if self.holds_alike(a, b) {
            return true;
        }
        let is_union = [a, b].iter().any(|of| matches!(of, Type::Union(_)));
        let mut pairs = a.members().iter().flat_map(|one| b.members().iter().map(move |other| (one, other)));
        plain(a) == plain(b) || is_union && pairs.any(|(one, other)| self.may_be_equal(one, other))
    }

    pub fn python_name(&self, decl: usize) -> Name {
        let class = &self.class_decls[decl];
        let exprs = &self.units[class.unit].module.exprs;
        let told = class.decl.decorators.iter().find_map(|id| match &exprs[*id].kind {
            ExprKind::Call(call) if exprs[call.callee].name().is_some_and(|name| &**name == "named") => {
                match &exprs[*call.args.first()?].kind {
                    ExprKind::Literal(Literal::Str(name)) => Some(name.clone()),
                    _ => None,
                }
            }
            _ => None,
        });
        told.filter(|_| !class.in_program()).unwrap_or_else(|| class.decl.own_name())
    }

    pub fn is_row_of(&self, row: &Type, of: &Type) -> bool {
        match (self.sides_of(row), self.args_as(of, classes::TUPLE)) {
            (Some(all), Some([item])) => all.iter().all(|one| self.may_be_equal(one, item)),
            _ => false,
        }
    }

    fn holds_alike(&self, a: &Type, b: &Type) -> bool {
        self.alike_args(a, b).is_some() || self.is_row_of(a, b) || self.is_row_of(b, a)
    }

    pub fn alike_args(&self, a: &Type, b: &Type) -> Option<&[Type]> {
        let class = a.class()?;
        let [one, other] = [class, b.class()?].map(|class| &self.infos[large(class.0)]);
        let is_alike = one.decl == other.decl && self.find_method(class, methods::EQUALS_LIKE).is_some();
        let mut pairs = one.args.iter().zip(&other.args);
        let may_be = is_alike && a != b && pairs.all(|(a, b)| self.may_be_equal(a, b));
        may_be.then_some(other.args.as_slice())
    }

    pub(super) fn share_record(&mut self, class: ClassId) {
        let is_record = self.infos[large(class.0)].data.is_some_and(|data| data.is_record);
        let is_shared = self.classes[class].fields.iter().all(|field| self.classes.is_shared(&field.kind));
        self.classes.0[large(class.0)].is_shared |= is_record && is_shared;
    }

    pub fn sides_of(&self, of: &Type) -> Option<Vec<Type>> {
        match of {
            Type::Tuple(all) => Some(all.to_vec()),
            _ => self.record_fields(of).map(|fields| fields.iter().map(|field| field.kind.clone()).collect()),
        }
    }
}
