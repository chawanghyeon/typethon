use types::syntax::diagnostics::{Code, Span, large};
use types::syntax::{self as ast, Compare, ExprKind as Ast, Literal, Many};
use types::{ExprId, ExprKind, LocalId, StmtKind, Type};

use crate::args::Sent;
use crate::context::FnCx;
use crate::sources::{Gives, Source};
use crate::{Checked, Failed};

pub(crate) type Unstarred = (ast::Call, Vec<Option<ExprId>>, Vec<(LocalId, ExprId)>);

impl FnCx<'_, '_> {
    pub(crate) fn set_slice(
        &mut self,
        made: ExprId,
        ends: &[Option<ast::ExprId>],
        (value, written): (ExprId, ast::ExprId),
        span: Span,
    ) -> Checked<Vec<StmtKind>> {
        let Some(func) = self.method_of(made, "__setslice__") else {
            let text = format!("cannot set a slice of {}", self.of(made));
            return self.fail(Code::UnsupportedOperator, span, text);
        };
        self.changeable(made)?;
        let kind = self.of(made);
        let of = self.world.unlent(&kind);
        let value = match self.fitted(value, &of) {
            Some(value) => value,
            None => {
                let text = format!("a slice of {kind} takes {kind}, got {}", self.of(value));
                return self.fail(Code::InvalidAssignment, self.exprs[written].span, text);
            }
        };
        self.handed(func, Some(made), &[value])?;
        let value = if self.is_new(value) { value } else { self.add(ExprKind::Copy(value), of, span) };
        let func = self.method_of(made, "own___setslice__").ok_or(Failed)?;
        let (local, read) = self.kept(value);
        let mut args = self.slice_ends(ends, span)?;
        args.push(read);
        let sent = self.send(func, made, args, span)?;
        Ok(vec![StmtKind::Set(local, value), StmtKind::Expr(sent)])
    }

    pub(crate) fn spread_tuple(
        &mut self,
        all: &[ast::ExprId],
        wanted: Option<&Type>,
        span: Span,
    ) -> Checked<ExprId> {
        let mut parts = Vec::new();
        let mut kept = Vec::new();
        for id in all {
            let Ast::Star(of) = self.exprs[*id].kind else {
                parts.push(self.expr(*id)?);
                continue;
            };
            let is_whole = matches!(self.exprs[of].kind, Ast::Name(_) | Ast::Tuple(_) | Ast::Attribute(..));
            let made = if is_whole { Some(self.expr(of)?) } else { None };
            let items = made.and_then(|made| Some((made, self.world.sides_of(&self.of(made))?)));
            let Some((made, items)) = items else {
                return self.spread_items(all, wanted, span);
            };
            let (local, read) = self.lent(made);
            kept.push((local, made));
            for (at, kind) in items.iter().enumerate() {
                parts.push(self.add(ExprKind::Field(read, at), kind.clone(), span));
            }
        }
        let whole = self.tuple_made(parts, span);
        Ok(self.after_all(kept, whole, span))
    }

    fn spread_one(
        &mut self,
        of: ast::ExprId,
        before: &[ast::ExprId],
        span: Span,
    ) -> Checked<(ExprId, Vec<Type>)> {
        let is_fixed = matches!(&self.exprs[of].kind, Ast::Name(name) if self.names.contains_key(name));
        if !is_fixed && before.iter().any(|one| self.runs(*one)) {
            return self.unsupported("a call before a `*` whose value that call may change", span);
        }
        let whole = self.expr(of)?;
        match self.world.sides_of(&self.of(whole)) {
            Some(sides) => Ok((whole, sides)),
            None => {
                let what = format!("`*` of {} for parameters that are not `*args`", self.of(whole));
                self.unsupported(&what, span)
            }
        }
    }

    pub(crate) fn unstarred(&mut self, sent: &Sent, takes_rest: bool) -> Checked<Option<Unstarred>> {
        let exprs = self.exprs;
        let ready = |number: usize| sent.made.get(number).copied().flatten();
        let is_star = |(number, id): (usize, &ast::ExprId)| {
            ready(number).is_none() && matches!(exprs[*id].kind, Ast::Star(_))
        };
        if takes_rest || !sent.call.args.iter().enumerate().any(is_star) {
            return Ok(None);
        }
        let (mut args, mut made, mut kept) = (Vec::new(), Vec::new(), Vec::new());
        for (number, id) in sent.call.args.iter().enumerate() {
            let of = match exprs[*id].kind {
                Ast::Star(of) if ready(number).is_none() => of,
                _ => {
                    args.push(*id);
                    made.push(ready(number));
                    continue;
                }
            };
            let span = exprs[*id].span;
            let (whole, sides) = self.spread_one(of, &sent.call.args[..number], span)?;
            let (local, read) = self.lent(whole);
            kept.push((local, whole));
            for (at, kind) in sides.into_iter().enumerate() {
                args.push(*id);
                made.push(Some(self.add(ExprKind::Field(read, at), kind, span)));
            }
        }
        let call = ast::Call { callee: sent.call.callee, args, keywords: sent.call.keywords.clone() };
        Ok(Some((call, made, kept)))
    }

    pub(crate) fn after_all(&mut self, kept: Vec<(LocalId, ExprId)>, whole: ExprId, span: Span) -> ExprId {
        let of = self.of(whole);
        kept.into_iter().rev().fold(whole, |inner, (local, value)| {
            self.add(ExprKind::Set(local, value, inner), of.clone(), span)
        })
    }

    fn spread_items(&mut self, all: &[ast::ExprId], wanted: Option<&Type>, span: Span) -> Checked<ExprId> {
        let rows: Vec<Vec<ast::ExprId>> = all.iter().map(|id| vec![*id]).collect();
        let list = self.list_for(wanted)?;
        let list = self.listed(Many::List, &rows, list.as_ref(), span)?;
        self.many_from(list, span)
    }

    pub(crate) fn list_for(&mut self, many: Option<&Type>) -> Checked<Option<Type>> {
        let of = many.and_then(|many| self.world.many_of(many));
        let decl = self.world.library_class("list").ok_or(Failed)?;
        Ok(of.map(|of| self.world.class_type(decl, vec![of])))
    }

    pub(crate) fn turned_rows(&mut self, rows: ast::ExprId, is_strict: bool, span: Span) -> Checked<Source> {
        let made = self.expr(rows)?;
        let made = match self.item_of(made).as_ref().and_then(|of| self.item_in(of)) {
            Some(of) if self.world.classes.is_shared(&of) => {
                let (local, read) = self.lent(made);
                let first = self.starts(local, made);
                let mut before = vec![first];
                if is_strict {
                    let check = self.world.library_for("check_rows", vec![of.clone()])?;
                    self.result_of(check, span)?;
                    before.push(StmtKind::Expr(self.add(
                        ExprKind::Call(check, vec![read]),
                        Type::None,
                        span,
                    )));
                }
                let turn = self.world.library_for("turned_rows", vec![of])?;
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

    pub(crate) fn picked(&mut self, of: ExprId, all: &[Type], index: ExprId, span: Span) -> Checked<ExprId> {
        let same = all.first().filter(|first| all.iter().all(|one| one == *first)).cloned();
        let Some(kind) = same.filter(|kind| self.world.classes.is_shared(kind)) else {
            let text = "a tuple read at a position that only the running program knows, whose items differ";
            return self.unsupported(text, span);
        };
        let (whole, read) = self.lent(of);
        let starts = self.starts(whole, of);
        let size = self.literal_int(i64::try_from(all.len()).map_err(|_| Failed)?, span);
        let place = self.library("tuple_place", vec![index, size], span)?;
        let (at, at_read) = self.kept(place);
        let part = |cx: &mut Self, at: usize| cx.add(ExprKind::Field(read, at), kind.clone(), span);
        let mut made = part(self, all.len() - 1);
        for number in (0..all.len() - 1).rev() {
            let here = self.literal_int(i64::try_from(number).map_err(|_| Failed)?, span);
            let test = self.add(ExprKind::Compare(Compare::Eq, at_read, here), Type::Bool, span);
            let one = part(self, number);
            made = self.add(ExprKind::Choice(test, one, made), kind.clone(), span);
        }
        Ok(self.blocked(vec![starts, StmtKind::Set(at, place)], made, span))
    }

    pub(crate) fn among(&mut self, item: ExprId, of: ExprId, span: Span) -> Checked<ExprId> {
        let all = self.world.sides_of(&self.of(of)).ok_or(Failed)?;
        let mut found = self.add(ExprKind::Literal(Literal::Bool(false)), Type::Bool, span);
        for (at, kind) in all.iter().enumerate().rev() {
            let part = self.add(ExprKind::Field(of, at), kind.clone(), span);
            if *kind == Type::None && self.world.is_any(&self.of(item)) {
                let is = self.is_member(item, vec![Type::None], span);
                found = self.add(ExprKind::Or(is, found), Type::Bool, span);
                continue;
            }
            let holds_none = |of: &Type| of.members().contains(&Type::None);
            let seen = self.of(item);
            if *kind == Type::None && !holds_none(&seen) || seen == Type::None && !holds_none(kind) {
                continue;
            }
            let same = self.same_or_equal(item, part, span)?;
            found = self.add(ExprKind::Or(same, found), Type::Bool, span);
        }
        Ok(found)
    }

    fn item_of(&self, made: ExprId) -> Option<Type> {
        self.item_in(&self.of(made))
    }

    fn item_in(&self, of: &Type) -> Option<Type> {
        let info = &self.world.infos[large(of.class()?.0)];
        let is_list = self.world.library_class("list") == Some(info.decl);
        info.args.first().filter(|_| is_list).cloned()
    }

    pub(crate) fn drained(&mut self, made: ExprId, span: Span) -> Checked<Source> {
        let made = match self.world.sides_of(&self.of(made)) {
            Some(all) => self.tuple_listed(made, &all, span)?,
            None if self.method_of(made, "value_at").is_some() => made,
            None => self.given_out(made, span)?,
        };
        let of = self.of(made);
        let gives_away =
            |of: &Type| !self.world.classes.is_shared(of) && !matches!(of, Type::Lent(_) | Type::Unknown);
        if !self.item_in(&of).is_some_and(|item| gives_away(&item)) || !self.is_new(made) {
            return self.object_source(made, span);
        }
        let (local, read) = self.kept(made);
        let known = ["reverse", "__len__", "pop"].map(|name| self.method_of(read, name));
        let [Some(turns), Some(counts), Some(pops)] = known else {
            return Err(Failed);
        };
        let turned = self.send(turns, read, Vec::new(), span)?;
        let count = self.send(counts, read, Vec::new(), span)?;
        let last = self.literal_int(-1, span);
        let item = self.send(pops, read, vec![last], span)?;
        let none = self.literal_int(0, span);
        let some = self.add(ExprKind::Compare(Compare::More, count, none), Type::Bool, span);
        let (taken, item_read) = self.kept(item);
        let done = self.add(ExprKind::Literal(Literal::Bool(true)), Type::Bool, span);
        let takes = self.blocked(vec![StmtKind::Set(taken, item)], done, span);
        let test = self.add(ExprKind::And(some, takes), Type::Bool, span);
        let before = vec![StmtKind::Set(local, made), StmtKind::Expr(turned)];
        Ok(Source::new(before, test, Gives::One(item_read)))
    }

    pub(crate) fn range_length(&mut self, args: &[ast::ExprId], span: Span) -> Checked<ExprId> {
        let mut ends = self.numbers("range", args)?;
        if ends.len() == 1 {
            ends.insert(0, self.literal_int(0, span));
        }
        if ends.len() == 2 {
            ends.push(self.literal_int(1, span));
        }
        self.library("range_length", ends, span)
    }
}
