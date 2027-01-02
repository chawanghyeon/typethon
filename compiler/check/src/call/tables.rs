use resolve::Bound;
use types::syntax::diagnostics::{Code, Span};
use types::syntax::{self as ast, Many};
use types::{ExprId, FuncId, Type};

use crate::context::FnCx;
use crate::{Checked, Failed};
use declare::func::infer::Binding;
use declare::name::names::{classes, methods};
use declare::world::in_program;

impl FnCx<'_, '_> {
    pub(super) fn made_by_maker(
        &mut self,
        decl: usize,
        call: &ast::Call,
        wanted: Option<&Type>,
        span: Span,
    ) -> Checked<Option<ExprId>> {
        let class = &self.world.class_decls[decl];
        let (unit, name) = (class.unit, class.decl.name.clone());
        if in_program(unit) {
            return Ok(None);
        }
        let table = match self.world.units[unit].found.bound(&format!("{name}__1_table")) {
            Some(Bound::Function(table)) => Some(*table),
            _ => None,
        };
        if let Some(table) = table
            && let Some(given) = self.table_told(call, span)?
        {
            return self.made_of_table((unit, table), given, span).map(Some);
        }
        let usual = || self.usual_form((unit, &name)).filter(|_| self.scope.unit != unit);
        match self.variant_named((unit, &name), call, false).or_else(usual) {
            Some(maker) => self.function((unit, maker), call, wanted, span).map(Some),
            None => Ok(None),
        }
    }

    fn table_told(&mut self, call: &ast::Call, span: Span) -> Checked<Option<ExprId>> {
        match call.args.as_slice() {
            [] if !call.keywords.is_empty() => {
                let rows = self.rows_by_words(call, span)?;
                self.listed(Many::Dict, &rows, None, span).map(Some)
            }
            [items] if call.keywords.is_empty() => self.table_read(*items, span),
            _ => Ok(None),
        }
    }

    fn table_read(&mut self, items: ast::ExprId, span: Span) -> Checked<Option<ExprId>> {
        if !self.is_table(items) {
            return self.table_of_mapping(items, span);
        }
        let made = self.expr(items)?;
        if self.world.args_as(&self.of(made), classes::DICT).is_some() {
            return Ok(Some(made));
        }
        self.listed(Many::Dict, &[vec![items]], None, span).map(Some)
    }

    fn made_of_table(&mut self, (unit, at): (usize, usize), given: ExprId, span: Span) -> Checked<ExprId> {
        let (decl, _) = self.world.units[unit].found.functions[at];
        let annotation = decl.params.first().and_then(|param| param.annotation).ok_or(Failed)?;
        let vars = self.world.vars_of(unit, decl);
        let mut binding = Binding { unit, found: vec![None; vars.len()], vars: &vars };
        binding.bind(self.world, annotation, &self.of(given));
        let args = binding.found.into_iter().collect::<Option<Vec<_>>>().ok_or(Failed)?;
        let func = self.world.instance(unit, at, args)?;
        let wanted = self.param_of(func, 0)?;
        let Some(given) = self.fitted(given, &wanted) else {
            return self.wrong_table(given, &wanted, span);
        };
        let result = self.result_of(func, span)?;
        Ok(self.called((func, false), vec![given], result, span))
    }

    fn wrong_table<T>(&mut self, given: ExprId, wanted: &Type, span: Span) -> Checked<T> {
        let text = format!("this takes {wanted}, got {}", self.of(given));
        self.fail(Code::InvalidArgumentType, span, text)
    }

    fn param_of(&self, func: FuncId, at: usize) -> Checked<Type> {
        let params = self.world.func(func).params.as_ref();
        params.and_then(|all| all.get(at)).map(|one| one.kind.clone()).ok_or(Failed)
    }

    pub(super) fn poured(
        &mut self,
        (made, name): (ExprId, &str),
        items: ast::ExprId,
        span: Span,
    ) -> Checked<Option<ExprId>> {
        let by_table = self.method_of(made, &format!("{name}_table"));
        if by_table.is_none() && self.method_of(made, methods::VALUE_AT).is_none() {
            return Ok(None);
        }
        let is_alike = self.is_table(items) || self.object_named(items).is_some_and(|of| of == self.of(made));
        if let Some(same) = self.method_of(made, &format!("{name}_same")).filter(|_| is_alike) {
            let given = self.expr(items)?;
            if self.of(given).class() == self.of(made).class() {
                return self.send(same, made, vec![given], span).map(Some);
            }
        }
        let Some(given) = self.table_read(items, span)? else {
            let rows = self.method_of(made, &format!("{name}_rows"));
            return rows.map(|rows| self.poured_into((rows, made), items, span)).transpose();
        };
        let Some(func) = by_table.or_else(|| self.method_of(made, name)) else {
            return Ok(None);
        };
        let wanted = self.param_of(func, 1)?;
        match self.fitted(given, &wanted) {
            Some(given) => self.send(func, made, vec![given], span).map(Some),
            None if by_table.is_none() => Ok(None),
            None => self.wrong_table(given, &wanted, self.exprs[items].span),
        }
    }

    fn poured_into(
        &mut self,
        (func, made): (FuncId, ExprId),
        items: ast::ExprId,
        span: Span,
    ) -> Checked<ExprId> {
        let given = self.expr(items)?;
        let wanted = self.param_of(func, 1)?;
        match self.fitted(given, &wanted) {
            Some(given) => self.send(func, made, vec![given], span),
            None => self.wrong_table(given, &wanted, self.exprs[items].span),
        }
    }
}
