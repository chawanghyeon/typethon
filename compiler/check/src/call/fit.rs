use types::syntax::diagnostics::{Code, Span, large};
use types::syntax::{self as ast, Name};
use types::{ClassId, ExprId, ExprKind, Type};

use crate::context::FnCx;
use crate::expr::displays::Step;
use crate::{Checked, Failed};
use declare::name::names::functions;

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
        let func = self.world.library_for(functions::TUPLE_OF, args)?;
        let result = self.result_of(func, span)?;
        Ok(self.add(ExprKind::Call(func, vec![list]), result, span))
    }

    pub(crate) fn expected(&mut self, id: ast::ExprId, wanted: Option<&Type>) -> Checked<ExprId> {
        self.wanted = wanted.map(|wanted| match wanted {
            Type::Lent(inner) | Type::To(inner) if self.scope.in_program() => (**inner).clone(),
            other => other.clone(),
        });
        let made = self.expr(id);
        self.wanted = None;
        made
    }

    fn is_plain_in(&self, got: &Type, wanted: &Type) -> bool {
        wanted.class().is_none() && !wanted.members().contains(got) && self.world.passes_for(got).is_some()
    }

    pub(crate) fn fitted(&mut self, made: ExprId, wanted: &Type) -> Option<ExprId> {
        let got = self.of(made);
        if got == *wanted || got == Type::Never {
            return Some(made);
        }
        if self.world.has_parts {
            self.fitted_part(made, got, wanted)
        } else {
            self.fitted_plain(made, &got, wanted)
        }
    }

    fn fitted_part(&mut self, made: ExprId, got: Type, wanted: &Type) -> Option<ExprId> {
        if let Type::Part(_) = wanted
            && !self.world.is_any(&got)
        {
            return self.as_part(made, wanted);
        }
        let told = self.told_of(made);
        let is_seen = got.class().is_none() || self.is_new(made) || !self.scope.in_program();
        if is_seen && self.world.fits_erased(&told, wanted) {
            return Some(made);
        }
        let got = if self.world.erased(wanted) == *wanted { got } else { told };
        self.fitted_plain(made, &got, wanted)
    }

    fn fitted_plain(&mut self, made: ExprId, got: &Type, wanted: &Type) -> Option<ExprId> {
        if self.world.is_any(wanted) || self.is_package(wanted) {
            return self.sent_outside(made, wanted);
        }
        if let Some(made) = self.given_whole(made, wanted) {
            return Some(made);
        }
        if let Some(made) = self.pointed_to(made, wanted) {
            return made;
        }
        let fits = self.world.fits(got, wanted);
        if !fits && (self.world.is_any(got) || self.is_package(got)) {
            return self.read_from_outside(made, got, wanted);
        }
        if let Some(made) = self.read_or_loosened(made, wanted, fits) {
            return Some(made);
        }
        if fits { self.turned_into(made, wanted) } else { self.turned_whole(made, wanted) }
    }

    fn pointed_to(&mut self, made: ExprId, wanted: &Type) -> Option<Option<ExprId>> {
        let (Type::Lent(inner) | Type::To(inner)) = wanted else { return None };
        Some(self.fitted(made, inner).map(|inner| match wanted {
            Type::Lent(_) => self.lend(inner),
            _ => self.point(inner, wanted),
        }))
    }

    fn read_or_loosened(&mut self, made: ExprId, wanted: &Type, fits: bool) -> Option<ExprId> {
        let read = if fits { None } else { self.read_at_once(made, wanted) };
        read.or_else(|| self.loosened(made, wanted))
    }

    fn turned_whole(&mut self, made: ExprId, wanted: &Type) -> Option<ExprId> {
        if self.world.record_fields(&self.of(made)).is_some() {
            let made = self.as_tuple(made);
            return self.fitted(made, wanted);
        }
        self.turned_parts(made, wanted).or_else(|| self.turned_member(made, wanted)).or_else(|| {
            self.learn_from(made, wanted);
            self.kept_items(made, wanted)
        })
    }

    fn turned_into(&mut self, made: ExprId, wanted: &Type) -> Option<ExprId> {
        let got = self.told_for(made, wanted);
        if self.is_plain_in(&got, wanted) {
            let value = self.plain(made).ok()?;
            return self.fitted(value, wanted);
        }
        if matches!(got, Type::Tuple(_)) && self.world.many_of(wanted).is_some() {
            return self.made_many(made, wanted);
        }
        let span = self.tree[made].span;
        let is_turned = |one: &Type| matches!(one, Type::Tuple(_)) || self.world.stands_for(one).is_some();
        if !matches!(wanted, Type::Union(_)) && got.is_union_of(is_turned) {
            return self.by_member(made, span, |cx, one| cx.fitted(one, wanted).ok_or(Failed)).ok();
        }
        let inner = if matches!(got, Type::Union(_)) { made } else { self.as_member(made, &got, wanted)? };
        Some(self.add(ExprKind::Into(inner), wanted.clone(), span))
    }

    fn told_for(&self, made: ExprId, wanted: &Type) -> Type {
        let has_parts = self.world.has_parts && self.world.erased(wanted) != *wanted;
        if has_parts && matches!(wanted, Type::Union(_)) { self.told_of(made) } else { self.of(made) }
    }

    fn as_member(&mut self, made: ExprId, got: &Type, wanted: &Type) -> Option<ExprId> {
        let Type::Union(all) = wanted else {
            return self.stands_for_protocol(got, wanted, self.tree[made].span).then_some(made);
        };
        let same = all.iter().find(|one| *one == got);
        let member = same.or_else(|| all.iter().find(|one| self.world.fits(got, one)))?.clone();
        self.fitted(made, &member)
    }

    pub(crate) fn opened(&mut self, made: ExprId) -> ExprId {
        let (own, span) = (self.of(made), self.tree[made].span);
        let boxed = declare::kind::kinds::boxed(&own);
        if own == boxed { made } else { self.add(ExprKind::Into(made), boxed, span) }
    }

    pub(crate) fn class_value(&self, name: &Name) -> Option<usize> {
        let is_local = self.names.contains_key(name) || self.stored.contains(name);
        if is_local { None } else { self.world.class_named(self.scope.unit, name) }
    }

    pub(crate) fn class_at(&self, id: ast::ExprId) -> Option<usize> {
        match &self.exprs[id].kind {
            ast::ExprKind::Name(name) => self.class_value(name),
            ast::ExprKind::Attribute(of, name) => match self.of_module(*of, name)? {
                (unit, resolve::Bound::Class(at)) => Some(self.world.units[unit].classes + at),
                _ => None,
            },
            _ => None,
        }
    }

    pub(crate) fn plain_class(&mut self, id: ast::ExprId) -> Option<ClassId> {
        self.without_vars(self.class_at(id)?)
    }

    fn without_vars(&mut self, decl: usize) -> Option<ClassId> {
        self.world.class_vars(decl).is_empty().then(|| self.world.class(decl, Vec::new()))
    }

    pub(crate) fn class_called(&mut self, name: &Name) -> Option<ClassId> {
        if let Some(class) = self.own_class(name) {
            return Some(class);
        }
        self.without_vars(self.class_value(name)?)
    }

    pub(crate) fn own_class(&self, name: &Name) -> Option<ClassId> {
        if !self.scope.in_program()
            && let Some((_, told)) = self.scope.vars.iter().find(|(var, _)| var == name)
        {
            return told.class();
        }
        let func = self.world.func(self.id);
        let first = func.decl.filter(|_| func.has(self.exprs, "classmethod"))?.params.first()?;
        let is_it = first.name == *name && !self.is_variable(name);
        self.scope.own.as_ref().filter(|_| is_it)?.class()
    }

    pub(crate) fn literal_int(&mut self, n: i64, span: Span) -> ExprId {
        self.add(ExprKind::Literal(ast::Literal::Int(n)), Type::Int, span)
    }

    pub(crate) fn fitted_items(
        &mut self,
        (name, made): (&str, &[ExprId]),
        args: &[Type],
        is_told: bool,
    ) -> Checked<Vec<ExprId>> {
        let mut given = Vec::new();
        for (at, (made, arg)) in made.iter().zip(args).enumerate() {
            if let Some(fitted) = self.fitted(*made, arg) {
                given.push(fitted);
                continue;
            }
            let (got, span) = (self.of(*made), self.tree[*made].span);
            if let Some(failed) = self.unfit(*made, arg, span) {
                return Err(failed);
            }
            let what = match (name, at) {
                ("dict", 0) => "dict keys",
                ("dict", _) => "dict values",
                ("set", _) => "set items",
                _ => "list elements",
            };
            let text = match is_told {
                true => format!("the {what} here must be {arg}, got {got}"),
                false => format!("{what} must share one type, got {arg} and {got}"),
            };
            return self.fail(Code::MismatchedTypes, span, text);
        }
        Ok(given)
    }
}
