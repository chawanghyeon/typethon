use types::syntax::Compare;
use types::syntax::diagnostics::{Code, Fix, Span, small};
use types::{ClassId, ExprId, ExprKind, FuncId, StmtKind, Type};

use crate::context::FnCx;
use crate::expr::derive::answered;
use crate::{Checked, Failed};
use declare::func::funcs::{Derive, EQUALS};
use declare::name::names::{functions, methods};

impl FnCx<'_, '_> {
    pub(super) fn unequal(&mut self, left: ExprId, right: ExprId, span: Span) -> Checked<Option<ExprId>> {
        if let Some(made) = self.sent_one(left, "__ne__", right, span)? {
            return Ok(Some(made));
        }
        let same = self.equal(left, right, span)?;
        Ok(same.map(|same| self.not(same, span)))
    }

    pub(super) fn equal(&mut self, left: ExprId, right: ExprId, span: Span) -> Checked<Option<ExprId>> {
        let of = self.of(left);
        if of == Type::Str {
            return self.library(functions::SAME_TEXT, vec![left, right], span).map(Some);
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

    pub(super) fn may_equal(&mut self, a: &Type, b: &Type) -> bool {
        self.world.may_be_equal(a, b) || self.takes_to_compare(a, b) || self.takes_to_compare(b, a)
    }

    fn takes_to_compare(&mut self, own: &Type, other: &Type) -> bool {
        let func = own.class().and_then(|class| self.world.method(class, "__eq__"));
        func.is_some_and(|func| self.takes_wide(func, other))
    }

    pub(super) fn takes_wide(&self, func: FuncId, of: &Type) -> bool {
        let params = self.world.func(func).params.as_ref();
        params.and_then(|params| params.get(1)).is_some_and(|param| {
            matches!(param.kind, Type::Union(_))
                && of.members().iter().all(|one| param.kind.members().contains(one))
        })
    }

    pub(super) fn alike(
        &mut self,
        op: Compare,
        left: ExprId,
        right: ExprId,
        span: Span,
    ) -> Checked<Option<ExprId>> {
        let (a, b) = (self.of(left), self.of(right));
        if a == b || !matches!(op, Compare::Eq | Compare::NotEq) {
            return Ok(None);
        }
        if let (Type::Tuple(all), Type::Tuple(others)) = (&a, &b)
            && all.len() == others.len()
        {
            return self.parts_equal(op, (left, all), (right, others), span).map(Some);
        }
        if self.world.is_row_of(&a, &b) {
            return self.row_equal(op, left, right, span).map(Some);
        }
        if self.world.is_row_of(&b, &a) {
            return self.row_equal(op, right, left, span).map(Some);
        }
        let args = self.world.alike_args(&a, &b).map(<[Type]>::to_vec);
        let (Some(args), Some(class)) = (args, a.class()) else { return Ok(None) };
        let at = self.world.find_method(class, methods::EQUALS_LIKE).ok_or(Failed)?;
        let func = self.world.method_at(class, at, args)?;
        let same = self.send(func, left, vec![right], span)?;
        Ok(Some(if op == Compare::NotEq { self.not(same, span) } else { same }))
    }

    fn row_equal(&mut self, op: Compare, row: ExprId, of: ExprId, span: Span) -> Checked<ExprId> {
        let sides = self.world.sides_of(&self.of(row)).ok_or(Failed)?;
        let (starts, [row, of]) = self.both_lent(row, of);
        let [size, item] = ["__len__", "__getitem__"].map(|name| self.method_of(of, name));
        let (size, wanted) = (size.ok_or(Failed)?, self.literal_int(small(sides.len()).into(), span));
        let size = self.send(size, of, Vec::new(), span)?;
        let mut whole = self.add(ExprKind::Compare(Compare::Eq, size, wanted), Type::Bool, span);
        for (at, side) in sides.iter().enumerate() {
            let place = self.literal_int(small(at).into(), span);
            let other = self.send(item.ok_or(Failed)?, of, vec![place], span)?;
            let one = self.part(row, at, side, span);
            whole = self.also_equal(whole, one, other)?;
        }
        let found = if op == Compare::NotEq { self.not(whole, span) } else { whole };
        Ok(self.blocked(starts, found, span))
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

    pub(super) fn may_be_below(&self, value: ExprId) -> bool {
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
        if self.scope.in_program() {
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

    pub(super) fn same_body(&mut self, of: &Type, span: Span) -> Checked<Vec<StmtKind>> {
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
            is_open(class) || home.is_some_and(|(home, _)| self.world.class_decls[home].in_program())
        })
    }

    pub(crate) fn same_or_equal(&mut self, left: ExprId, right: ExprId, span: Span) -> Checked<ExprId> {
        let of = self.of(left);
        if self.of(right) != of || !of.members().iter().any(|one| self.may_differ_from_itself(one)) {
            return self.compared(Compare::Eq, left, right, span);
        }
        let ((one, left_read), (other, right_read)) = (self.lent(left), self.lent(right));
        let func = self.world.library_for(functions::RAW_IS, vec![of])?;
        let is = self.add(ExprKind::Call(func, vec![left_read, right_read]), Type::Bool, span);
        let equal = self.compared(Compare::Eq, left_read, right_read, span)?;
        let whole = self.add(ExprKind::Or(is, equal), Type::Bool, span);
        let whole = self.add(ExprKind::Set(other, right, whole), Type::Bool, span);
        Ok(self.add(ExprKind::Set(one, left, whole), Type::Bool, span))
    }
}
