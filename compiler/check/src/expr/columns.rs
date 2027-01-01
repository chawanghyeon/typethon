use types::syntax::diagnostics::{Code, Fix, Span};
use types::syntax::{self as ast, Compare, ExprKind as Ast, Literal, Many};
use types::{ExprId, ExprKind, StmtKind, Type};

use crate::context::FnCx;
use crate::stmt::sources::{Gives, Source};
use crate::stmt::stores::Given;
use crate::{Checked, Failed};
use declare::name::names::functions;

impl FnCx<'_, '_> {
    pub(crate) fn no_rows_beside(&mut self, id: ast::ExprId) -> Checked<()> {
        if !matches!(self.exprs[id].kind, Ast::Star(_)) {
            return Ok(());
        }
        let text = "`*` beside another argument of `zip` makes tuples of a length that only the running program knows";
        let help = Fix::help("join the rows first: `zip(*[first, *rows])` gives one list for each column");
        self.fail_with(Code::InvalidCall, self.exprs[id].span, text, help)
    }

    pub(crate) fn turned_rows(&mut self, rows: ast::ExprId, is_strict: bool, span: Span) -> Checked<Source> {
        let made = self.expr(rows)?;
        let made = self.even_rows(made, span)?;
        let made = match self.item_of(made).as_ref().and_then(|of| self.item_in(of)) {
            Some(of) if self.world.classes.is_shared(&of) => {
                let (local, read) = self.lent(made);
                let first = self.starts(local, made);
                let mut before = vec![first];
                if is_strict {
                    let check = self.world.library_for(functions::CHECK_ROWS, vec![of.clone()])?;
                    self.result_of(check, span)?;
                    before.push(StmtKind::Expr(self.add(
                        ExprKind::Call(check, vec![read]),
                        Type::None,
                        span,
                    )));
                }
                let turn = self.world.library_for(functions::TURNED_ROWS, vec![of])?;
                let result = self.result_of(turn, span)?;
                let turned = self.add(ExprKind::Call(turn, vec![read]), result, span);
                self.blocked(before, turned, span)
            }
            _ => {
                let text = format!(
                    "`zip(*...)` takes a list of lists of values that never change, got {}",
                    self.of(made)
                );
                return self.fail(Code::InvalidArgumentType, self.exprs[rows].span, text);
            }
        };
        self.object_source(made, span)
    }

    fn even_rows(&mut self, made: ExprId, span: Span) -> Checked<ExprId> {
        let row = self.item_of(made);
        let lent = row.as_ref().and_then(Type::lent).and_then(|row| self.item_in(row));
        if lent.is_some_and(|of| self.world.classes.is_shared(&of)) {
            return self.each_row(made, span, |cx, row| cx.part_of(row, "__copy__", Vec::new(), span));
        }
        let sides = row.and_then(|row| self.world.sides_of(&row));
        let Some(sides) = sides.filter(|all| all.windows(2).all(|two| two[0] == two[1])) else {
            return Ok(made);
        };
        self.each_row(made, span, |cx, row| cx.tuple_listed(row, &sides, span))
    }

    fn each_row(
        &mut self,
        rows: ExprId,
        span: Span,
        part: impl Fn(&mut Self, ExprId) -> Checked<ExprId>,
    ) -> Checked<ExprId> {
        let mut source = self.object_source(rows, span)?;
        let Gives::One(row) = source.gives else {
            return Err(Failed);
        };
        source.gives = Gives::One(part(self, row)?);
        let step = self.step_of(source, span);
        self.gathered(Many::List, step, None, span)
    }

    pub(super) fn gathered_again(
        &mut self,
        func: ast::ExprId,
        values: &[ExprId],
        span: Span,
    ) -> Checked<Option<ExprId>> {
        let names = [("list", Many::List), ("tuple", Many::List), ("set", Many::Set)];
        let written = self.exprs[func].name().filter(|name| self.is_unhidden(name));
        let found = names.into_iter().find(|(name, _)| written.is_some_and(|written| **written == **name));
        let (Some((name, how)), [only]) = (found, values) else {
            return Ok(None);
        };
        let source = self.object_source(*only, span)?;
        let step = self.step_of(source, span);
        let made = self.gathered(how, step, None, span)?;
        if name == "tuple" { self.many_from(made, span).map(Some) } else { Ok(Some(made)) }
    }

    fn rows_zipped(&self, value: ast::ExprId) -> Option<ast::ExprId> {
        let Ast::Call(call) = &self.exprs[value].kind else { return None };
        let [only] = call.args.as_slice() else { return None };
        match self.exprs[*only].kind {
            Ast::Star(rows) if self.is_builtin(call.callee, "zip") => Some(rows),
            _ => None,
        }
    }

    pub(crate) fn told_columns(
        &mut self,
        targets: &[ast::ExprId],
        value: ast::ExprId,
        span: Span,
    ) -> Checked<Option<Vec<StmtKind>>> {
        let [target] = targets else { return Ok(None) };
        let (Ast::Tuple(names) | Ast::List(names)) = &self.exprs[*target].kind else {
            return Ok(None);
        };
        if !self.reads_zip(value) {
            return Ok(None);
        }
        let rows = self.rows_zipped(value).map(|rows| self.collected(Many::List, rows, None, span));
        let rows = rows.transpose()?;
        let sides = rows.and_then(|rows| self.item_of(rows)).and_then(|row| self.world.sides_of(&row));
        let (Some(rows), Some(sides)) = (rows, sides) else {
            let made = self.first_rows(value, names, span)?;
            return self.set(*target, &Given { made, written: value, at: None }).map(Some);
        };
        if sides.iter().any(|side| !self.world.classes.is_shared(side)) {
            let text = format!("`zip(*...)` takes rows of values that never change, got {}", self.of(rows));
            return self.fail(Code::InvalidArgumentType, span, text);
        }
        let (local, read) = self.lent(rows);
        let mut out = vec![self.starts(local, rows), self.told_empty(read, names.len(), span)?];
        let mut columns = Vec::new();
        for (at, side) in sides.iter().enumerate() {
            let column = self
                .each_row(read, span, |cx, row| Ok(cx.add(ExprKind::Field(row, at), side.clone(), span)))?;
            columns.push(self.many_from(column, span)?);
        }
        let made = self.tuple_made(columns, span);
        out.extend(self.set(*target, &Given { made, written: value, at: None })?);
        Ok(Some(out))
    }

    fn reads_zip(&self, value: ast::ExprId) -> bool {
        self.known_call(value).is_some_and(|(name, call)| {
            name == "zip" || name == "map" && call.args.iter().skip(1).any(|one| self.reads_zip(*one))
        })
    }

    fn first_rows(&mut self, value: ast::ExprId, names: &[ast::ExprId], span: Span) -> Checked<ExprId> {
        let mut source = self.source(value)?;
        if !names.iter().any(|name| matches!(self.exprs[*name].kind, Ast::Star(_))) {
            self.stops_after(&mut source, names.len(), span)?;
        }
        let step = self.step_of(source, span);
        self.gathered(Many::List, step, None, span)
    }

    fn told_empty(&mut self, rows: ExprId, wanted: usize, span: Span) -> Checked<StmtKind> {
        let long = self.part_of(rows, "__len__", Vec::new(), span)?;
        let none = self.literal_int(0, span);
        let wanted = self.literal_int(i64::try_from(wanted).map_err(|_| Failed)?, span);
        let is_empty = self.add(ExprKind::Compare(Compare::Eq, long, none), Type::Bool, span);
        let count = self.add(ExprKind::Choice(is_empty, none, wanted), Type::Int, span);
        let is_open = self.add(ExprKind::Literal(Literal::Bool(false)), Type::Bool, span);
        self.library(functions::FAIL_UNPACK, vec![count, wanted, is_open], span).map(StmtKind::Expr)
    }
}
