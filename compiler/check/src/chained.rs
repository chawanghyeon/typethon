use types::syntax::diagnostics::Span;
use types::syntax::{self as ast, Literal, Name};
use types::{ExprId, StmtKind, Type};

use crate::Checked;
use crate::context::FnCx;

impl FnCx<'_, '_> {
    fn takes_several(&self, made: ExprId, call: &ast::Call) -> bool {
        let of = self.of(made);
        call.args.len() != 1
            && call.keywords.is_empty()
            && ["set", "frozenset"].iter().any(|one| self.world.args_as(&of, one).is_some())
    }

    pub(crate) fn several_sets(
        &mut self,
        made: ExprId,
        name: &Name,
        call: &ast::Call,
        span: Span,
    ) -> Checked<Option<ExprId>> {
        let is_new = matches!(&**name, "union" | "intersection" | "difference");
        let changes = matches!(&**name, "update" | "intersection_update" | "difference_update");
        if !(is_new || changes) || !self.takes_several(made, call) {
            return Ok(None);
        }
        let one =
            |arg: &ast::ExprId| ast::Call { callee: call.callee, args: vec![*arg], keywords: Vec::new() };
        if is_new && call.args.is_empty() {
            return Ok(Some(self.copied(made, span)));
        }
        if is_new {
            let mut whole = made;
            for arg in &call.args {
                whole = self.sent_to(whole, name, &one(arg), span)?;
            }
            return Ok(Some(whole));
        }
        let mut body = Vec::new();
        for arg in &call.args {
            body.push(StmtKind::Expr(self.sent_to(made, name, &one(arg), span)?));
        }
        let none = self.literal(&Literal::None, span)?;
        Ok(Some(self.blocked(body, none, span)))
    }

    pub(crate) fn part_of_number(&mut self, made: ExprId, name: &str, span: Span) -> Checked<Option<ExprId>> {
        let of = self.of(made);
        let zero = if of == Type::Float { Literal::Float(0.0) } else { Literal::Int(0) };
        match (&of, name) {
            (Type::Int | Type::Float, "real") | (Type::Int, "numerator") => Ok(Some(made)),
            (Type::Int | Type::Float, "imag") => self.literal(&zero, span).map(Some),
            (Type::Int, "denominator") => Ok(Some(self.literal_int(1, span))),
            _ => Ok(None),
        }
    }

    pub(crate) fn asked_object(&mut self, name: &str, value: ExprId, span: Span) -> Checked<Option<ExprId>> {
        let asked = match name {
            "abs" => "__abs__",
            "round" => "__round__",
            "int" => "__int__",
            "float" => "__float__",
            "anext" => "__anext__",
            _ => return Ok(None),
        };
        match self.method_of(value, asked) {
            Some(func) => self.send(func, value, Vec::new(), span).map(Some),
            None => Ok(None),
        }
    }
}
