use types::syntax::diagnostics::{Code, Fix, Span, large};
use types::syntax::{ExprId, ExprKind};
use types::{FuncId, Mode, Type};

use crate::func::funcs::{Func, Key};
use crate::kind::kinds::boxed;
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

    pub fn gives_kept(&self, unit: usize, result: ExprId) -> bool {
        let exprs = &self.units[unit].module.exprs;
        match &exprs[result].kind {
            ExprKind::Name(_) => true,
            ExprKind::Subscript(of, _) => exprs[*of]
                .name()
                .is_some_and(|name| &**name == classes::GENERATOR && self.special(unit, name).is_none()),
            _ => false,
        }
    }

    pub fn stepped(&mut self, owner: FuncId, at: usize, kind: Type) -> Checked<FuncId> {
        let key = Key::Stepped { owner, at, kind: kind.clone() };
        if let Some(id) = self.made.get(&key) {
            return Ok(*id);
        }
        let known = self.func(owner);
        let mut params = known.params.clone().ok_or(Failed)?;
        let param = params.get_mut(at).ok_or(Failed)?;
        let is_self = at == 0 && known.home.is_some() && boxed(&param.kind) == kind;
        (param.kind, param.mode) = (kind, if is_self { param.mode } else { Mode::Keep });
        let mut func = Func::written(known.scope.clone(), known.decl.ok_or(Failed)?, known.span);
        (func.home, func.around, func.captured) = (known.home, known.around.clone(), known.captured);
        (func.params, func.result, func.lends) = (Some(params), known.result.clone(), known.lends);
        (func.is_told, func.waits) = (known.is_told, known.waits);
        Ok(self.push(key, func))
    }
}
