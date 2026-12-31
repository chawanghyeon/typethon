use types::syntax::diagnostics::{Span, large};
use types::syntax::{self as ast, Name};
use types::{ClassId, ExprId, ExprKind, Type};

use crate::context::FnCx;
use crate::displays::Step;
use crate::world::World;
use crate::{Checked, Failed};

impl World<'_> {
    pub(crate) fn type_of(&self, id: ClassId) -> Type {
        crate::kinds::boxed(&self.own_type(id))
    }

    pub(crate) fn many_of(&self, of: &Type) -> Option<Type> {
        let class = of.class()?;
        let info = &self.infos[large(class.0)];
        let is_many = self.library_class("tuple") == Some(info.decl);
        info.args.first().filter(|_| is_many).cloned()
    }

    pub(crate) fn fits(&self, got: &Type, wanted: &Type) -> bool {
        if got == wanted || *got == Type::Never {
            return true;
        }
        if let Type::Lent(wanted) = wanted {
            return self.fits(crate::lent::inside(got), wanted);
        }
        if wanted.class().is_none() && self.stands_for(got).is_some_and(|of| self.fits(&of, wanted)) {
            return true;
        }
        if self.is_any(wanted) && self.goes_into_any(got) {
            return true;
        }
        self.fits_by_kind(got, wanted)
    }

    fn fits_by_kind(&self, got: &Type, wanted: &Type) -> bool {
        match (got, wanted) {
            (Type::Lent(_), _) => false,
            (Type::Union(all), _) => all.iter().all(|one| self.fits(one, wanted)),
            (_, Type::Union(all)) => all.iter().any(|one| self.fits(got, one)),
            (Type::Tuple(all), Type::Class(..) | Type::Bare(..)) => {
                self.many_of(wanted).is_some_and(|of| all.iter().all(|one| self.fits(one, &of)))
            }
            _ => {
                let base = wanted.class().filter(|_| !matches!(wanted, Type::Bare(..)));
                got.class().zip(base).is_some_and(|(class, base)| self.classes.is_below(class, base))
            }
        }
    }
}

impl FnCx<'_, '_> {
    fn made_many(&mut self, made: ExprId, wanted: &Type) -> Option<ExprId> {
        let (of, span) = (self.world.many_of(wanted)?, self.tree[made].span);
        let Type::Tuple(all) = self.of(made) else {
            return None;
        };
        let (mut first, mut parts) = (Vec::new(), Vec::new());
        if let ExprKind::Make(made) = &self.tree[made].kind {
            parts.clone_from(made);
        } else {
            let (local, read) = self.lent(made);
            first.push(self.starts(local, made));
            parts = self.fields_of(read, &all, span);
        }
        let mut steps = Vec::new();
        for part in parts {
            steps.push(Step::of(self.fitted(part, &of)?));
        }
        let list = self.filled(ast::Many::List, steps, vec![of], span).ok()?;
        let many = self.many_from(list, span).ok()?;
        Some(if first.is_empty() { many } else { self.blocked(first, many, span) })
    }

    pub(crate) fn many_from(&mut self, list: ExprId, span: Span) -> Checked<ExprId> {
        let class = self.of(list).class().ok_or(Failed)?;
        let args = self.world.infos[large(class.0)].args.clone();
        let func = self.world.library_for("tuple_of", args)?;
        let result = self.result_of(func, span)?;
        Ok(self.add(ExprKind::Call(func, vec![list]), result, span))
    }

    pub(crate) fn expected(&mut self, id: ast::ExprId, wanted: Option<&Type>) -> Checked<ExprId> {
        self.wanted = wanted.map(|wanted| match wanted {
            Type::Lent(inner) => (**inner).clone(),
            other => other.clone(),
        });
        let made = self.expr(id);
        self.wanted = None;
        made
    }

    fn is_plain_in(&self, got: &Type, wanted: &Type) -> bool {
        wanted.class().is_none() && !wanted.members().contains(got) && self.world.stands_for(got).is_some()
    }

    pub(crate) fn fitted(&mut self, made: ExprId, wanted: &Type) -> Option<ExprId> {
        let got = self.of(made);
        if got == *wanted || got == Type::Never {
            return Some(made);
        }
        if self.world.is_any(wanted) {
            return self.any_from(made);
        }
        if let Type::Lent(inner) = wanted {
            let inner = self.fitted(made, inner)?;
            return Some(self.lend(inner));
        }
        let fits = self.world.fits(&got, wanted);
        if self.world.is_any(&got) && !fits {
            return self.read_as(made, wanted);
        }
        if let Some(made) = self.loosened(made, wanted) {
            return Some(made);
        }
        if fits { self.turned_into(made, wanted) } else { self.turned_whole(made, wanted) }
    }

    fn turned_whole(&mut self, made: ExprId, wanted: &Type) -> Option<ExprId> {
        if self.world.record_fields(&self.of(made)).is_some() {
            let made = self.as_tuple(made);
            return self.fitted(made, wanted);
        }
        self.turned_parts(made, wanted).or_else(|| {
            self.learn_from(made, wanted);
            self.kept_items(made, wanted)
        })
    }

    fn turned_into(&mut self, made: ExprId, wanted: &Type) -> Option<ExprId> {
        let got = self.of(made);
        if self.is_plain_in(&got, wanted) {
            let value = self.plain(made).ok()?;
            return self.fitted(value, wanted);
        }
        if matches!(got, Type::Tuple(_)) && self.world.many_of(wanted).is_some() {
            return self.made_many(made, wanted);
        }
        let span = self.tree[made].span;
        if let Type::Union(all) = &got
            && !matches!(wanted, Type::Union(_))
            && all.iter().any(|one| matches!(one, Type::Tuple(_)) || self.world.stands_for(one).is_some())
        {
            return self.by_member(made, span, |cx, one| cx.fitted(one, wanted).ok_or(Failed)).ok();
        }
        if let (Type::Union(all), false) = (wanted, matches!(got, Type::Union(_))) {
            let member = all
                .iter()
                .find(|one| **one == got)
                .or_else(|| all.iter().find(|one| self.world.fits(&got, one)))?;
            let member = member.clone();
            let inner = self.fitted(made, &member)?;
            return Some(self.add(ExprKind::Into(inner), wanted.clone(), span));
        }
        Some(self.add(ExprKind::Into(made), wanted.clone(), span))
    }

    pub(crate) fn opened(&mut self, made: ExprId) -> ExprId {
        let (own, span) = (self.of(made), self.tree[made].span);
        let boxed = crate::kinds::boxed(&own);
        if own == boxed { made } else { self.add(ExprKind::Into(made), boxed, span) }
    }

    pub(crate) fn class_value(&self, name: &Name) -> Option<usize> {
        let is_local = self.names.contains_key(name) || self.stored.contains(name);
        if is_local { None } else { self.world.class_named(self.scope.unit, name) }
    }

    pub(crate) fn class_at(&self, id: ast::ExprId) -> Option<usize> {
        match &self.exprs[id].kind {
            ast::ExprKind::Name(name) => self.class_value(name),
            ast::ExprKind::Attribute(of, name) => match &self.exprs[*of].kind {
                ast::ExprKind::Name(home) if !self.is_variable(home) => {
                    let home = self.world.module_unit(self.scope.unit, home)?;
                    match self.world.member(home, name)? {
                        (unit, resolve::Bound::Class(at)) => Some(self.world.units[unit].classes + at),
                        _ => None,
                    }
                }
                _ => None,
            },
            _ => None,
        }
    }

    pub(crate) fn class_called(&mut self, name: &Name) -> Option<ClassId> {
        if let Some(class) = self.own_class(name) {
            return Some(class);
        }
        let decl = self.class_value(name).filter(|decl| self.world.class_vars(*decl).is_empty())?;
        Some(self.world.class(decl, Vec::new()))
    }

    pub(crate) fn own_class(&self, name: &Name) -> Option<ClassId> {
        let func = self.world.func(self.id);
        let first = func.decl.filter(|_| func.has(self.exprs, "classmethod"))?.params.first()?;
        let is_it = first.name == *name && !self.is_variable(name);
        self.scope.own.as_ref().filter(|_| is_it)?.class()
    }

    pub(crate) fn literal_int(&mut self, n: i64, span: Span) -> ExprId {
        self.add(ExprKind::Literal(ast::Literal::Int(n)), Type::Int, span)
    }
}
