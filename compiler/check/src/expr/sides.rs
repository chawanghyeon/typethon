use types::syntax::diagnostics::{Code, Span};
use types::syntax::{self as ast, ExprKind as Ast};
use types::{ExprId, ExprKind, Type};

use crate::Checked;
use crate::context::FnCx;

impl FnCx<'_, '_> {
    pub(super) fn or_shown(&mut self, id: ast::ExprId) -> Checked<ExprId> {
        let before = self.world.errors.len();
        let made = self.expr(id);
        let span = self.exprs[id].span;
        let is_choice = matches!(self.exprs[id].kind, Ast::Choice { .. } | Ast::And(_) | Ast::Or(_));
        let is_apart = |error: &types::syntax::diagnostics::Diagnostic| {
            error.code == Code::UnsupportedOperator && error.span == span
        };
        if made.is_ok() || !is_choice || !matches!(&self.world.errors[before..], [only] if is_apart(only)) {
            return made;
        }
        self.world.errors.truncate(before);
        match &self.exprs[id].kind {
            Ast::Choice { test, then, other } => self.choice_shown(*test, [*then, *other], span),
            Ast::And(values) => self.either_shown(values, true, span),
            Ast::Or(values) => self.either_shown(values, false, span),
            _ => made,
        }
    }

    pub(crate) fn text_of(&mut self, id: ast::ExprId) -> Checked<ExprId> {
        let made = self.expr_shown(id)?;
        self.shown_text(made, self.exprs[id].span)
    }

    fn choice_shown(&mut self, test: ast::ExprId, sides: [ast::ExprId; 2], span: Span) -> Checked<ExprId> {
        let (test, (yes, no)) = self.tested(test)?;
        let outer = self.narrowed.clone();
        self.narrow(&yes);
        let then = self.text_of(sides[0])?;
        self.back_to(outer.clone());
        self.narrow(&no);
        let other = self.text_of(sides[1])?;
        self.back_to(outer);
        Ok(self.add(ExprKind::Choice(test, then, other), Type::Str, span))
    }

    fn either_shown(&mut self, values: &[ast::ExprId], and: bool, span: Span) -> Checked<ExprId> {
        let [first, last] = values else {
            return self.expr(values[0]);
        };
        let value = self.expr(*first)?;
        let (yes, no) = self.known(value);
        let (local, read) = self.lent(value);
        let test = self.truth(read)?;
        let left = self.of(read).without(|one| !and && *one == Type::None);
        let kept = self.seen_as(read, left);
        let first = self.shown_text(kept, span)?;
        let outer = self.narrowed.clone();
        self.narrow(if and { &yes } else { &no });
        let last = self.text_of(*last)?;
        self.back_to(outer);
        let (then, other) = if and { (last, first) } else { (first, last) };
        let choice = self.add(ExprKind::Choice(test, then, other), Type::Str, span);
        Ok(self.add(ExprKind::Set(local, value, choice), Type::Str, span))
    }

    pub(super) fn only_false(&self, id: ast::ExprId, value: ExprId) -> Vec<Type> {
        let (Ast::And(_), ExprKind::Set(_, left, choice)) = (&self.exprs[id].kind, &self.tree[value].kind)
        else {
            return Vec::new();
        };
        let ExprKind::Choice(_, mut last, _) = self.tree[*choice].kind else {
            return Vec::new();
        };
        while let ExprKind::Into(inner) = self.tree[last].kind {
            last = inner;
        }
        let (left, last) = (self.of(*left), self.of(last));
        left.members().iter().filter(|one| !last.members().contains(one)).cloned().collect()
    }
}
