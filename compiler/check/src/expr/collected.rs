use declare::name::names::methods;
use types::syntax::diagnostics::Span;
use types::syntax::{self as ast, ExprKind as Ast, Many};
use types::{ExprId, Type};

use super::displays::Step;
use crate::Checked;
use crate::context::FnCx;

impl FnCx<'_, '_> {
    pub(crate) fn collected(
        &mut self,
        how: Many,
        items: ast::ExprId,
        wanted: Option<&Type>,
        span: Span,
    ) -> Checked<ExprId> {
        if how == Many::Dict
            && let Some(table) = self.table_of_any(items, span)
        {
            return Ok(table);
        }
        if how == Many::Dict
            && let Some(table) = self.table_of_mapping(items, span)?
        {
            return Ok(table);
        }
        if wanted.is_some() && self.is_empty_display(items) {
            return self.listed(how, &[], wanted, span);
        }
        if how == Many::Dict && self.is_table(items) {
            return self.listed(how, &[vec![items]], wanted, span);
        }
        let step = if self.is_handed(items) {
            let made = self.expr(items)?;
            let source = self.drained(made, span)?;
            Step { is_whole: true, ..self.step_of(source, span) }
        } else {
            self.steps_over(items, span)?
        };
        self.gathered(how, step, wanted, span)
    }

    pub(crate) fn is_table(&mut self, items: ast::ExprId) -> bool {
        if matches!(self.exprs[items].kind, Ast::Many { .. }) || self.known_call(items).is_some() {
            return matches!(self.exprs[items].kind, Ast::Many { how: Many::Dict, .. });
        }
        let errors = self.world.errors.len();
        let of = self.expr(items).map(|made| self.of(made));
        self.world.errors.truncate(errors);
        of.is_ok_and(|of| {
            of.class().is_some_and(|of| self.world.find_method(of, methods::VALUE_AT).is_some())
        })
    }

    fn is_handed(&self, items: ast::ExprId) -> bool {
        let local = self.exprs[items].name().and_then(|name| self.names.get(name));
        local.is_some() && self.gone == local.copied()
    }
}
