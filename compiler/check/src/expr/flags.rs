use types::syntax::diagnostics::{Code, Span};
use types::syntax::{self as ast, Many};
use types::{ClassId, ExprId, ExprKind, Type};

use crate::context::FnCx;
use crate::expr::displays::Step;
use crate::{Checked, Failed};

impl FnCx<'_, '_> {
    pub(crate) fn bits_of(&mut self, of: ExprId, value: ExprId, span: Span) -> Checked<ExprId> {
        let made = self.of(of);
        self.fitted(value, &Type::Int).ok_or(Failed)?;
        Ok(self.add(ExprKind::Make(vec![value]), made, span))
    }

    pub(crate) fn members_shown(&mut self, of: ExprId, span: Span) -> Checked<ExprId> {
        let class = self.of(of).class().ok_or(Failed)?;
        let members = self.world.members_of(class).ok_or(Failed)?;
        let mut steps = Vec::new();
        for (name, value) in members.numbers() {
            let sides = vec![self.text_literal(&name, span), self.literal_int(value, span)];
            let of = Type::Tuple([Type::Str, Type::Int].into());
            steps.push(Step::of(self.add(ExprKind::Make(sides), of, span)));
        }
        self.filled(Many::List, steps, Vec::new(), span)
    }

    pub(super) fn no_bits(&mut self, class: ClassId, span: Span) -> ExprId {
        let zero = self.literal_int(0, span);
        self.add(ExprKind::Make(vec![zero]), self.world.own_type(class), span)
    }

    pub(super) fn flag_made(&mut self, class: ClassId, by: ast::ExprId, span: Span) -> Checked<ExprId> {
        let made = self.expr(by)?;
        if self.of(made) == self.world.own_type(class) {
            return Ok(made);
        }
        if self.of(made) != Type::Int {
            let text = format!("`{}` takes int, got {}", self.world.classes[class].name, self.of(made));
            return self.fail(Code::InvalidArgumentType, self.exprs[by].span, text);
        }
        let none = self.no_bits(class, span);
        self.part_of(none, "made", vec![made], span)
    }
}
