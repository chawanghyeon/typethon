use types::syntax::diagnostics::{Code, Span};
use types::syntax::{self as ast, Compare, ExprKind as Ast, Literal};
use types::{Constant, ExprId, ExprKind, Type};

use crate::Checked;
use crate::context::FnCx;
use crate::stmt::matches::Matched;
use crate::stmt::narrow::Sides;

impl FnCx<'_, '_> {
    pub(super) fn value_pattern(
        &mut self,
        value: ast::ExprId,
        subject: ExprId,
        span: Span,
    ) -> Checked<Matched> {
        let of = self.of(subject);
        if self.world.is_any(&of) {
            return self.any_value_pattern(value, subject, span);
        }
        if self.is_none(value) {
            if !of.members().contains(&Type::None) {
                return self.fail(Code::InvalidPattern, span, format!("`None` can never match {of}"));
            }
            let test = self.is_member(subject, vec![Type::None], span);
            return Ok(self.told(test, subject, |one| *one == Type::None));
        }
        let made = self.expr(value)?;
        let got = self.of(made);
        if let Some(test) = self.number_matched((subject, &of), made, span)? {
            return Ok(Matched { test: Some(test), ..Matched::always(Vec::new()) });
        }
        let Some(member) = of.members().iter().find(|one| *one.plain() == got).cloned() else {
            let shown = match &self.exprs[value].kind {
                Ast::Literal(Literal::Bool(yes)) => format!("`{}`", if *yes { "True" } else { "False" }),
                _ => format!("a pattern of type {got}"),
            };
            return self.fail(Code::InvalidPattern, span, format!("{shown} can never match {of}"));
        };
        let known = match Constant::of_kind(&self.told_of(made)) {
            Some(value) => self.values_known(subject, std::slice::from_ref(value)),
            None => Sides::default(),
        };
        let seen = self.seen_as(subject, member.clone());
        let mut test = self.compared(Compare::Eq, seen, made, span)?;
        if matches!(of, Type::Union(_)) {
            let is = self.is_member(subject, vec![member.clone()], span);
            test = self.add(ExprKind::And(is, test), Type::Bool, span);
        }
        let (mut yes, no) = known;
        if yes.is_empty() {
            yes.extend(self.spot(subject).map(|spot| (spot, member)));
        }
        let no = (!no.is_empty()).then_some(no);
        Ok(Matched { test: Some(test), yes, no, binds: Vec::new() })
    }

    fn number_matched(
        &mut self,
        (subject, of): (ExprId, &Type),
        made: ExprId,
        span: Span,
    ) -> Checked<Option<ExprId>> {
        let got = self.of(made);
        let counts = |one: &Type| one.plain().is_number() || self.world.stands_for(one) == Some(Type::Int);
        let numbers = of.members().iter().filter(|one| counts(one) || **one == Type::Bool);
        let numbers: Vec<Type> = numbers.cloned().collect();
        if !counts(&got) || numbers.iter().all(|one| *one.plain() == got) {
            return Ok(None);
        }
        let seen = self.seen_as(subject, Type::union(numbers.clone()));
        let same = self.compared(Compare::Eq, seen, made, span)?;
        if numbers.len() == of.members().len() {
            return Ok(Some(same));
        }
        let is = self.is_member(subject, numbers, span);
        Ok(Some(self.add(ExprKind::And(is, same), Type::Bool, span)))
    }

    fn any_value_pattern(&mut self, value: ast::ExprId, subject: ExprId, span: Span) -> Checked<Matched> {
        if self.is_none(value) {
            let (test, (yes, no)) = self.any_tested(subject, &[Type::None], span)?;
            return Ok(Matched { test: Some(test), yes, no: Some(no), binds: Vec::new() });
        }
        let made = self.expr(value)?;
        let test = match self.any_is_flag(subject, made, span)? {
            Some(test) => test,
            None => self.compared(Compare::Eq, subject, made, span)?,
        };
        Ok(Matched { test: Some(test), ..Matched::always(Vec::new()) })
    }
}
