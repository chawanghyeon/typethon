use declare::name::names::methods;
use types::syntax::diagnostics::Span;
use types::syntax::{self as ast, ExprKind as Ast, Many};
use types::{ExprId, StmtKind, Type};

use super::displays::Step;
use crate::context::FnCx;
use crate::{Checked, Failed};

impl FnCx<'_, '_> {
    pub(crate) fn collected(
        &mut self,
        how: Many,
        items: ast::ExprId,
        wanted: Option<&Type>,
        span: Span,
    ) -> Checked<ExprId> {
        if how == Many::Dict
            && let Some(table) = self.table_from(items, wanted, span)?
        {
            return Ok(table);
        }
        if wanted.is_some() && self.is_empty_display(items) {
            return self.listed(how, &[], wanted, span);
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

    pub(super) fn reserved(&self, how: Many, ready: &[(Step, Vec<ExprId>, bool)]) -> Option<usize> {
        let is_plain = |(step, given, is_whole): &(Step, Vec<ExprId>, bool)| {
            step.around.is_empty() && !is_whole && given.len() == 1
        };
        let is_fixed = how == Many::List && !ready.is_empty() && ready.iter().all(is_plain);
        is_fixed.then_some(ready.len())
    }

    pub(super) fn reserves(&mut self, list: ExprId, count: usize, span: Span) -> Checked<StmtKind> {
        let count = self.literal_int(i64::try_from(count).map_err(|_| Failed)?, span);
        self.part_of(list, methods::MAKE_ROOM, vec![count], span).map(StmtKind::Expr)
    }

    pub(super) fn put_at(
        &mut self,
        list: ExprId,
        (at, mut given): (usize, Vec<ExprId>),
        span: Span,
    ) -> Checked<StmtKind> {
        given.insert(0, self.literal_int(i64::try_from(at).map_err(|_| Failed)?, span));
        self.part_of(list, methods::PLACE, given, span).map(StmtKind::Expr)
    }

    fn table_from(
        &mut self,
        items: ast::ExprId,
        wanted: Option<&Type>,
        span: Span,
    ) -> Checked<Option<ExprId>> {
        if let Some((of, view)) = self.viewed(items)
            && &*view == "items"
            && self.is_table(of)
        {
            return self.collected(Many::Dict, of, wanted, span).map(Some);
        }
        if let Some(table) = self.table_of_any(items, span) {
            return Ok(Some(table));
        }
        if let Some(table) = self.table_of_mapping(items, span)? {
            return Ok(Some(table));
        }
        if wanted.is_some() && self.is_empty_display(items) || !self.is_table(items) {
            return Ok(None);
        }
        self.listed(Many::Dict, &[vec![items]], wanted, span).map(Some)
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
