use types::syntax::diagnostics::{Code, Span};
use types::syntax::{Literal, Many};
use types::{ExprId, ExprKind, ParamType, Start, Type};

use crate::context::FnCx;
use crate::{Checked, Failed};
use declare::name::names::classes;

impl FnCx<'_, '_> {
    pub(crate) fn default_for(&mut self, param: &ParamType, span: Span) -> Checked<ExprId> {
        let start = param.default.as_ref().ok_or(Failed)?;
        if matches!(start, Start::Empty) && self.world.args_as(&param.kind, classes::LIST).is_some() {
            return self.listed(Many::List, &[], Some(&param.kind), span);
        }
        self.default(start, span)
    }

    pub(crate) fn default(&mut self, start: &Start, span: Span) -> Checked<ExprId> {
        match start {
            Start::Empty => Ok(self.tuple_made(Vec::new(), span)),
            Start::Literal(value) => self.literal(value, span),
            Start::Value(at) => {
                let kind = self.world.values[*at].kind.clone().ok_or(Failed)?;
                Ok(self.add(ExprKind::Global(*at), kind, span))
            }
        }
    }

    pub(crate) fn literal(&mut self, value: &Literal, span: Span) -> Checked<ExprId> {
        if *value == Literal::HugeInt {
            return self.fail(Code::IntegerOverflow, span, "this int does not fit in 64 bits");
        }
        if matches!(value, Literal::Bytes(_)) {
            let held = self.add(ExprKind::Literal(value.clone()), Type::Str, span);
            let decl = self.world.library_class(classes::BYTES).ok_or(Failed)?;
            return self.made_object(decl, vec![held], span);
        }
        let of = declare::func::signatures::literal_type(value);
        Ok(self.add(ExprKind::Literal(value.clone()), of, span))
    }
}
