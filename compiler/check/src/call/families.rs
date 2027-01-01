use types::syntax::diagnostics::{Span, large};
use types::syntax::{Literal, Name};
use types::{ClassId, ExprId, FuncId, Mode, StmtKind, Type};

use crate::call::objects::{Parts, Sends, Shown};
use crate::context::FnCx;
use crate::{Checked, Failed};
use declare::func::funcs::{Derive, has};
use declare::name::names::functions;

impl FnCx<'_, '_> {
    pub(super) fn is_in_family(&self, class: ClassId) -> bool {
        self.world.classes[class].is_open || self.world.held_as(class).class() != Some(class)
    }

    pub(super) fn family_given(
        &mut self,
        made: ExprId,
        (class, of): (ClassId, &Type),
        sends: Sends,
    ) -> Option<ExprId> {
        let span = self.tree[made].span;
        let (value, is_part) = match sends {
            Sends::Whole => (self.fitted(made, of)?, false),
            Sends::Part(is_part) => (self.copied(made, span), is_part),
        };
        let value = self.fitted(value, of)?;
        let (local, read) = self.kept(value);
        let number = if self.world.classes[class].is_open {
            let func = self.world.derived(Derive::Family, of);
            self.called((func, false), vec![read], Type::Int, span)
        } else {
            self.object_number(class, span)
        };
        let (numbered, number_read) = self.kept(number);
        let held = self.world.held_as(class);
        let whole = self.fitted(read, &held)?;
        let is_part = self.literal(&Literal::Bool(is_part), span).ok()?;
        let args = vec![whole, number_read, is_part];
        let sent = self.made_by(functions::OUTSIDE_OBJECT, vec![held], args, span)?;
        Some(self.blocked(vec![StmtKind::Set(local, value), StmtKind::Set(numbered, number)], sent, span))
    }

    pub(super) fn family_read(&mut self, made: ExprId, of: &Type) -> Option<ExprId> {
        let (span, mut out) = (self.tree[made].span, Vec::new());
        let lent = self.object_lent(made, (of, Mode::Read), &mut out)?;
        let copy = self.copied(lent, span);
        Some(self.blocked(out, copy, span))
    }

    pub(crate) fn family_body(&mut self, of: &Type, span: Span) -> Checked<Vec<StmtKind>> {
        let class = of.class().ok_or(Failed)?;
        let mut below = self.world.family_below(self.world.infos[large(class.0)].decl);
        below.sort_by_key(|at| self.world.lineage(*at).len());
        let read = self.given(0, span);
        let mut number = self.object_number(class, span);
        for at in below {
            let one = self.world.class(at, Vec::new());
            if one != class {
                let other = self.object_number(one, span);
                number = self.when_class((read, one), other, number, span)?;
            }
        }
        Ok(vec![StmtKind::Return(Some(number))])
    }

    pub(super) fn base_told(&mut self, shown: &Shown, parts: &mut Parts) -> Checked<()> {
        let base = self.world.classes[shown.class].base;
        let base = base.filter(|_| self.world.held_as(shown.class).class() != Some(shown.class));
        if let Some(base) = base {
            let made = self.object_class(base, shown.span)?;
            parts.tell("base _".to_owned(), made);
        }
        Ok(())
    }

    pub(super) fn abstract_told(
        &mut self,
        (func, name): (FuncId, &Name),
        span: Span,
        parts: &mut Parts,
    ) -> Checked<bool> {
        let func = self.world.func(func);
        let exprs = &self.world.units[func.scope.unit].module.exprs;
        let marked = |mark: &str| func.decl.is_some_and(|decl| has(exprs, &decl.decorators, mark));
        if !marked("abstractmethod") {
            return Ok(false);
        }
        let kind = if marked("property") { "hidden" } else { "abstract" };
        let none = self.library(functions::PACKAGE_OF_NONE, Vec::new(), span)?;
        parts.tell(format!("{kind} {name}"), none);
        Ok(true)
    }
}
