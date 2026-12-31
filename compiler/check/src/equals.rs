use types::syntax::Compare;
use types::syntax::diagnostics::{Code, Fix, Span, large};
use types::{ClassId, ExprId, ExprKind, StmtKind, Type};

use crate::context::FnCx;
use crate::derive::answered;
use crate::funcs::{Derive, EQUALS};
use crate::kinds::boxed;
use crate::world::World;
use crate::{Checked, Failed};

impl World<'_> {
    pub(crate) fn is_comparable(&self, class: ClassId) -> bool {
        self.infos[large(class.0)].data.is_some_and(|data| data.equals)
            || self.find_method(class, "__eq__").is_some()
    }

    pub(crate) fn compares_with(&self, class: ClassId) -> Type {
        let (mut top, mut at) = (class, self.classes[class].base);
        while let Some(above) = at {
            if self.is_comparable(above) {
                top = above;
            }
            at = self.classes[above].base;
        }
        boxed(&self.own_type(top))
    }
}

impl FnCx<'_, '_> {
    pub(crate) fn unequal(&mut self, left: ExprId, right: ExprId, span: Span) -> Checked<Option<ExprId>> {
        if let Some(made) = self.sent_one(left, "__ne__", right, span)? {
            return Ok(Some(made));
        }
        let same = self.equal(left, right, span)?;
        Ok(same.map(|same| self.not(same, span)))
    }

    pub(crate) fn equal(&mut self, left: ExprId, right: ExprId, span: Span) -> Checked<Option<ExprId>> {
        let of = self.of(left);
        if of == Type::Str {
            return self.library("same_text", vec![left, right], span).map(Some);
        }
        if of.is_number() || of == Type::Bool {
            return Ok(Some(self.add(ExprKind::Compare(Compare::Eq, left, right), Type::Bool, span)));
        }
        if (self.may_be_below(left) || self.may_be_below(right)) && self.has_equal(&of) {
            return self.same_class_first(left, right, span).map(Some);
        }
        if self.method_of(left, "__eq__").is_some() {
            return self.sent_one(left, "__eq__", right, span);
        }
        if !self.has_equal(&of) {
            return Ok(None);
        }
        let func = self.world.derived(Derive::Equal, &of);
        Ok(Some(self.add(ExprKind::Call(func, vec![left, right]), Type::Bool, span)))
    }

    fn has_equal(&self, of: &Type) -> bool {
        match of {
            Type::Tuple(all) | Type::Union(all) => all.iter().all(|one| self.has_equal(one)),
            Type::Func(_) | Type::Raw(_) => false,
            _ => of
                .class()
                .is_none_or(|class| self.world.is_comparable(class) || self.world.classes[class].is_protocol),
        }
    }

    pub(crate) fn may_be_below(&self, value: ExprId) -> bool {
        self.of(value).class().is_some() && self.exact_class(value).is_none()
    }

    fn one_equal(&mut self, class: ClassId, span: Span) -> Checked<()> {
        let below = self.world.overrider(class, "__eq__");
        let Some(below) = below.filter(|below| self.world.find_method(*below, "__eq__").is_none()) else {
            return Ok(());
        };
        let (own, below) = (&self.world.classes[class].name, &self.world.classes[below].name);
        let text = format!(
            "`{below}` compares its objects by another `__eq__` than `{own}`, and CPython picks one of the two by the classes of both objects"
        );
        let help = Fix::help(format!("let `{below}` inherit `__eq__`, or compare the fields"));
        self.fail_with(Code::SubclassAsBase, span, text, help)
    }

    fn same_class_first(&mut self, left: ExprId, right: ExprId, span: Span) -> Checked<ExprId> {
        let class = self.of(left).class().ok_or(Failed)?;
        if self.scope.unit == 0 {
            self.one_equal(class, span)?;
        }
        if self.world.classes[class].is_protocol {
            let within = self.world.type_of(class);
            let right = self.fitted(right, &within).ok_or(Failed)?;
            let func = self.world.derived(Derive::SameWithin(class), &self.world.own_type(class));
            self.world.reach(class, EQUALS, vec![within], None);
            return Ok(self.add(ExprKind::Virtual(func, vec![left, right]), Type::Bool, span));
        }
        let wanted = self.world.compares_with(class);
        let right = self.fitted(right, &wanted).ok_or(Failed)?;
        let func = self.world.derived(Derive::Same, &self.world.own_type(class));
        self.world.reach(class, EQUALS, Vec::new(), None);
        Ok(self.add(ExprKind::Virtual(func, vec![left, right]), Type::Bool, span))
    }

    pub(crate) fn same_body(&mut self, of: &Type, span: Span) -> Checked<Vec<StmtKind>> {
        let (left, right) = (self.given(0, span), self.given(1, span));
        let class = of.class().ok_or(Failed)?;
        if !self.world.is_comparable(class) {
            return self.never_body(span);
        }
        let mut out = Vec::new();
        let other = self.type_number(right, span)?;
        let own = self.literal_int(i64::from(class.0), span);
        let is_same = self.add(ExprKind::Compare(Compare::Eq, other, own), Type::Bool, span);
        if self.world.classes[class].is_open {
            let is_below = self.add(ExprKind::IsClass(right, class), Type::Bool, span);
            let differs = self.not(is_same, span);
            let test = self.add(ExprKind::And(differs, is_below), Type::Bool, span);
            let turned = self.same_class_first(right, left, span)?;
            out.push(answered(test, turned, span));
        }
        let answer = if self.world.find_method(class, "__eq__").is_some() {
            self.sent_one(left, "__eq__", right, span)?.ok_or(Failed)?
        } else {
            let seen = self.seen_as(right, of.clone());
            let func = self.world.derived(Derive::Equal, of);
            let same = self.add(ExprKind::Call(func, vec![left, seen]), Type::Bool, span);
            self.add(ExprKind::And(is_same, same), Type::Bool, span)
        };
        out.push(StmtKind::Return(Some(answer)));
        Ok(out)
    }

    fn may_differ_from_itself(&self, of: &Type) -> bool {
        let is_open = |class: ClassId| matches!(of, Type::Class(..)) && self.world.classes[class].is_open;
        of.class().is_some_and(|class| {
            let home = self.world.find_method(class, "__eq__");
            is_open(class) || home.is_some_and(|(home, _)| self.world.class_decls[home].unit == 0)
        })
    }

    pub(crate) fn same_or_equal(&mut self, left: ExprId, right: ExprId, span: Span) -> Checked<ExprId> {
        let of = self.of(left);
        if self.of(right) != of || !of.members().iter().any(|one| self.may_differ_from_itself(one)) {
            return self.compared(Compare::Eq, left, right, span);
        }
        let ((one, left_read), (other, right_read)) = (self.lent(left), self.lent(right));
        let func = self.world.library_for("raw_is", vec![of])?;
        let is = self.add(ExprKind::Call(func, vec![left_read, right_read]), Type::Bool, span);
        let equal = self.compared(Compare::Eq, left_read, right_read, span)?;
        let whole = self.add(ExprKind::Or(is, equal), Type::Bool, span);
        let whole = self.add(ExprKind::Set(other, right, whole), Type::Bool, span);
        Ok(self.add(ExprKind::Set(one, left, whole), Type::Bool, span))
    }
}
