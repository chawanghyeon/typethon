use types::syntax::diagnostics::{Code, Fix, Span};
use types::syntax::{self as ast, Binary, ExprKind as AstKind};
use types::{StmtKind, Type};

use crate::context::FnCx;
use crate::{Checked, Failed};

impl<'a> FnCx<'_, 'a> {
    pub(super) fn augmented(
        &mut self,
        to: ast::ExprId,
        op: Binary,
        by: ast::ExprId,
        span: Span,
    ) -> Checked<Vec<StmtKind>> {
        if let Some(out) = self.changed_outside((to, op, by), span)? {
            return Ok(out);
        }
        if let AstKind::Subscript(of, at) = self.exprs[to].kind {
            if let AstKind::Slice(_) = self.exprs[at].kind {
                return self.changed_slice(self.exprs[to].span);
            }
            return self.item_changed((of, at), op, by, span);
        }
        if let Some(out) = self.property_changed((to, op, by), span)? {
            return Ok(out);
        }
        let place = self.target(to)?;
        self.changeable(place)?;
        let (place, mut out) = self.steady(place, span);
        let read = self.read(place);
        let of = self.of(read);
        let Some(made) = self.changed_by(op, (read, by), &mut out, span)? else {
            return Ok(out);
        };
        let (wanted, got) = (of, self.of(made));
        if wanted != got {
            let text = format!("this would change the type from {wanted} to {got}");
            let started = match &self.exprs[to].kind {
                AstKind::Name(name) => self.started_as_float(name),
                _ if got == Type::Float => self.field_as_float(place),
                _ => None,
            };
            let fix = started.unwrap_or(Fix::help("give the new value a name of its own"));
            return self.fail_with(Code::InvalidAssignment, span, text, fix);
        }
        let held = self.of(place);
        let made = self.fitted(made, &held).ok_or(Failed)?;
        self.now_holds(place, made);
        out.push(StmtKind::Store(place, made));
        Ok(out)
    }
}
