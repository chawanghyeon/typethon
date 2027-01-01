use std::sync::Arc;

use types::syntax::diagnostics::{large, small};
use types::{ClassId, ExprKind, FuncType, Function, Type};

use crate::world::World;

impl World<'_> {
    pub(crate) fn erased(&self, of: &Type) -> Type {
        let all = |all: &[Type]| all.iter().map(|one| self.erased(one)).collect::<Vec<_>>();
        match of {
            Type::Part(part) => part.of.clone(),
            Type::Tuple(parts) => Type::Tuple(all(parts).into()),
            Type::Union(parts) => Type::union(all(parts)),
            Type::Raw(of) => Type::Raw(Arc::new(self.erased(of))),
            Type::Lent(of) => Type::Lent(Arc::new(self.erased(of))),
            Type::To(of) => Type::To(Arc::new(self.erased(of))),
            Type::Func(of) => {
                let params = of.params.iter().map(|(mode, of)| (*mode, self.erased(of))).collect();
                Type::Func(Arc::new(FuncType { params, result: self.erased(&of.result) }))
            }
            _ => self.erased_class(of).unwrap_or_else(|| of.clone()),
        }
    }

    fn erased_class(&self, of: &Type) -> Option<Type> {
        let id = *self.plain.get(&of.class()?)?;
        let shown = self.infos[large(id.0)].shown.clone();
        Some(if matches!(of, Type::Bare(..)) { Type::Bare(id, shown) } else { Type::Class(id, shown) })
    }

    pub(crate) fn fits_erased(&self, got: &Type, wanted: &Type) -> bool {
        self.erased(got) == self.erased(wanted) && self.parts_fit(got, wanted)
    }

    fn parts_fit(&self, got: &Type, wanted: &Type) -> bool {
        match (got, wanted) {
            (Type::Raw(_), Type::Raw(_)) => true,
            _ if got == wanted => true,
            (Type::Tuple(all), Type::Tuple(more)) => {
                all.iter().zip(more.iter()).all(|(one, other)| self.parts_fit(one, other))
            }
            (Type::Class(id, _) | Type::Bare(id, _), Type::Class(other, _) | Type::Bare(other, _)) => {
                let (one, other) = (&self.infos[large(id.0)], &self.infos[large(other.0)]);
                one.args.iter().zip(&other.args).all(|(one, other)| self.parts_fit(one, other))
            }
            (Type::Func(one), Type::Func(other)) => {
                let pairs = one.params.iter().zip(&other.params);
                pairs.into_iter().all(|((_, one), (_, other))| self.parts_fit(other, one))
                    && self.parts_fit(&one.result, &other.result)
            }
            _ => self.fits(got, wanted),
        }
    }

    pub(crate) fn note_plain(&mut self, id: ClassId) {
        let info = &self.infos[large(id.0)];
        let args: Vec<Type> = info.args.iter().map(|one| self.erased(one)).collect();
        if args != info.args {
            let plain = self.class(info.decl, args);
            self.plain.insert(id, plain);
        }
    }

    pub(crate) fn erase(&mut self) {
        if self.plain.is_empty() && !self.has_parts {
            return;
        }
        let mut done = std::mem::take(&mut self.done);
        done.iter_mut().for_each(|function| self.erase_function(function));
        self.done = done;
        for at in 0..self.classes.0.len() {
            let mut fields = std::mem::take(&mut self.classes.0[at].fields);
            fields.iter_mut().for_each(|field| field.kind = self.erased(&field.kind));
            self.classes.0[at].fields = fields;
        }
        for at in 0..self.funcs.len() {
            let mut params = self.funcs[at].params.take();
            params.iter_mut().flatten().for_each(|param| param.kind = self.erased(&param.kind));
            self.funcs[at].params = params;
            self.funcs[at].result = self.funcs[at].result.take().map(|of| self.erased(&of));
        }
        for at in 0..self.values.len() {
            self.values[at].kind = self.values[at].kind.take().map(|of| self.erased(&of));
        }
    }

    fn erase_function(&self, function: &mut Function) {
        function.locals.iter_mut().for_each(|local| local.kind = self.erased(&local.kind));
        function.result = self.erased(&function.result);
        function.gives = function.gives.as_ref().map(|of| self.erased(of));
        for expr in function.tree.exprs_mut() {
            expr.of = self.erased(&expr.of);
            match &mut expr.kind {
                ExprKind::Is(_, members) => {
                    members.iter_mut().for_each(|one| *one = self.erased(one));
                }
                ExprKind::IsClass(_, id) => *id = self.plain.get(id).copied().unwrap_or(*id),
                _ => {}
            }
        }
    }

    pub(crate) fn plain_classes(&self) -> Vec<ClassId> {
        let all = (0..self.classes.0.len()).map(|at| ClassId(small(at)));
        all.filter(|id| !self.plain.contains_key(id)).collect()
    }
}
