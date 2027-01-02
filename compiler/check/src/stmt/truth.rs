use types::syntax::diagnostics::{Code, Span};
use types::syntax::{Compare, Literal};
use types::{ExprId, ExprKind, Type};

use crate::Checked;
use crate::context::FnCx;
use declare::name::names::functions;

impl FnCx<'_, '_> {
    fn text_truth(&mut self, made: ExprId, span: Span) -> Checked<ExprId> {
        let long = self.library(functions::RAW_TEXT_BYTES, vec![made], span)?;
        let zero = self.literal_int(0, span);
        Ok(self.add(ExprKind::Compare(Compare::NotEq, long, zero), Type::Bool, span))
    }

    fn standing_truth(&mut self, made: ExprId, span: Span) -> Checked<ExprId> {
        if self.world.stands_for(&self.of(made)).is_none() {
            return self.object_truth(made, span);
        }
        let value = self.plain(made)?;
        self.truth(value)
    }

    pub(crate) fn truth(&mut self, made: ExprId) -> Checked<ExprId> {
        let (of, span) = (self.of(made), self.tree[made].span);
        let zero = match &of {
            Type::Bool => return Ok(made),
            Type::Int => Literal::Int(0),
            Type::Float => Literal::Float(0.0),
            Type::Str => return self.text_truth(made, span),
            Type::Union(all) => return self.union_truth(made, all, span),
            Type::None if self.held_none(made) => return Ok(self.truth_of(false, span)),
            Type::None | Type::Never | Type::Unknown => {
                let text = "this value is always None, so the test has one answer";
                return self.fail(Code::ImplicitTruthiness, span, text);
            }
            _ => return self.standing_truth(made, span),
        };
        let zero = self.literal(&zero, span)?;
        Ok(self.add(ExprKind::Compare(Compare::NotEq, made, zero), Type::Bool, span))
    }

    fn union_truth(&mut self, made: ExprId, all: &[Type], span: Span) -> Checked<ExprId> {
        let (local, read) = self.read_once(made);
        let all: Vec<&Type> = all.iter().filter(|one| **one != Type::None).collect();
        let whole =
            self.any_member(
                read,
                &all,
                span,
                |cx, one, is, seen| {
                    if cx.may_be_false(one) { cx.truth(seen) } else { Ok(is) }
                },
            )?;
        Ok(self.with_read(local, made, whole))
    }

    pub(crate) fn any_member(
        &mut self,
        read: ExprId,
        all: &[&Type],
        span: Span,
        holds: impl Fn(&mut Self, &Type, ExprId, ExprId) -> Checked<ExprId>,
    ) -> Checked<ExprId> {
        let mut whole = self.add(ExprKind::Literal(Literal::Bool(false)), Type::Bool, span);
        for one in all {
            let is = self.is_member(read, vec![(*one).clone()], span);
            let seen = self.seen_as(read, (*one).clone());
            let holds = holds(self, one, is, seen)?;
            let both = self.add(ExprKind::And(is, holds), Type::Bool, span);
            whole = self.add(ExprKind::Or(whole, both), Type::Bool, span);
        }
        Ok(whole)
    }

    fn may_be_false(&mut self, of: &Type) -> bool {
        if self.world.stands_for(of).is_some() {
            return true;
        }
        match of.class() {
            Some(class) => {
                ["__bool__", "__len__"].iter().any(|name| self.world.method(class, name).is_some())
            }
            None => !matches!(of, Type::Tuple(_) | Type::Func(_)),
        }
    }

    fn object_truth(&mut self, made: ExprId, span: Span) -> Checked<ExprId> {
        let of = self.of(made);
        if let Type::Tuple(all) = &of {
            return Ok(self.add(ExprKind::Literal(Literal::Bool(!all.is_empty())), Type::Bool, span));
        }
        if let Some(count) = self.key_told(made, functions::KEY_COUNT, span)? {
            return self.truth(count);
        }
        if let Some(class) = of.class() {
            if let Some(func) = self.world.method(class, "__bool__") {
                return self.send(func, made, Vec::new(), span);
            }
            if let Some(func) = self.world.method(class, "__len__") {
                let long = self.send(func, made, Vec::new(), span)?;
                return self.truth(long);
            }
        }
        let text = format!("a {of} is always true, so the test has one answer");
        self.fail(Code::ImplicitTruthiness, span, text)
    }
}
