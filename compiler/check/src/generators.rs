use std::sync::Arc;

use types::syntax::diagnostics::{Code, Edit, Fix, Span, large};
use types::syntax::{self as ast, Compare, ExprKind as Ast, Literal, StmtKind as AstStmt};
use types::{ExprId, ExprKind, LocalId, Stmt, StmtKind, Type};

use crate::context::FnCx;
use crate::displays::Step;
use crate::flow::each_expr;
use crate::paired::{only_returned, waits_for_first};
use crate::sources::{Gives, Source, wrapped, wrapped_until};
use crate::world::World;
use crate::{Checked, Failed};

pub(crate) const GENEXPR: &str = "<genexpr>";
const PINNED: &str =
    "an iterator can only be stored in a variable, looped over with `for` or passed to `next`";
const PIN: &str = "an iterator stays in the variable or loop its generator call made, so it never moves once it has started";

pub(crate) struct Yields {
    pub(crate) gives: Option<Type>,
    pub(crate) result: Type,
    pub(crate) delegates: bool,
}

impl Yields {
    fn waiting(parts: Option<(Type, Type)>) -> Self {
        let result = parts.map_or(Type::Unknown, |(_, result)| result);
        Self { gives: Some(Type::None), result, delegates: false }
    }
}

impl World<'_> {
    pub(crate) fn iterated(&self, of: &Type) -> Option<(Type, Type)> {
        let class = of.class().filter(|_| self.classes.is_iterator(of))?;
        match self.infos[large(class.0)].args.as_slice() {
            [gives, result] => Some((gives.clone(), result.clone())),
            _ => None,
        }
    }

    pub(crate) fn iterator(&mut self, gives: Type, result: Type) -> Checked<Type> {
        let decl = self.library_class("Generator").ok_or(Failed)?;
        Ok(self.class_type(decl, vec![gives, result]))
    }

    pub(crate) fn pinned<T>(&mut self, span: Span, text: &str) -> Checked<T> {
        self.error_with(Code::PinnedIterator, span, text, Fix::help(PIN));
        Err(Failed)
    }
}

impl<'a> FnCx<'_, 'a> {
    pub(crate) fn generator(&mut self) -> Option<Yields> {
        let func = self.world.func(self.id);
        let parts = func.result.as_ref().and_then(|result| self.world.iterated(result));
        if func.waits {
            return Some(Yields::waiting(parts));
        }
        let decl = func.decl?;
        let (exprs, name, result) = (self.exprs, func.name.clone(), func.result.clone());
        let mut has_yield = false;
        each_expr(exprs, self.body, &mut |id| {
            has_yield |= matches!(exprs[id].kind, Ast::Yield(_) | Ast::YieldFrom(_));
        });
        if let (true, true, Some(gives)) =
            (decl.is_async, has_yield, result.as_ref().and_then(|result| self.world.waited_items(result)))
        {
            return Some(Yields { gives: Some(gives), result: Type::None, delegates: false });
        }
        if decl.is_async {
            return Some(Yields::waiting(parts));
        }
        self.yields_by_hand((has_yield, parts, result), &name, decl)
    }

    fn yields_by_hand(
        &mut self,
        (has_yield, parts, result): (bool, Option<(Type, Type)>, Option<Type>),
        name: &str,
        decl: &ast::Function,
    ) -> Option<Yields> {
        let (exprs, unit) = (self.exprs, self.scope.unit);
        let span = decl.result.map_or(self.world.func(self.id).span, |id| exprs[id].span);
        let gives_kept = decl.result.is_some_and(|id| unit > 0 && exprs[id].name().is_some());
        match (has_yield, parts, result) {
            (true, Some((Type::None, _)), _) if unit == 0 => {
                let text = format!("`{name}` yields values; an `Iterator[None]` yields nothing");
                let span = decl.result.map_or(span, |id| self.item_span(id));
                self.world.error(Code::InvalidGenerator, span, text);
                Some(Yields { gives: Some(Type::Unknown), result: Type::Unknown, delegates: false })
            }
            (true, Some((gives, result)), _) => Some(Yields { gives: Some(gives), result, delegates: false }),
            (true, None, None) => {
                let known = self.hints.get(&self.world.func(self.id).span.start).cloned();
                Some(Yields { gives: None, result: known.unwrap_or(Type::Unknown), delegates: false })
            }
            (true, None, Some(result)) => {
                if !result.is_unknown() {
                    let text = format!("`{name}` has `yield`, so calling it gives an iterator");
                    let help = Fix::help("annotate it `Iterator[...]` of the type it yields");
                    self.world.error_with(Code::InvalidGenerator, span, text, help);
                }
                Some(Yields { gives: Some(Type::Unknown), result: Type::Unknown, delegates: false })
            }
            (false, Some((gives, result)), _) if !gives_kept => {
                self.needs_yield(name, span);
                Some(Yields { gives: Some(gives), result, delegates: true })
            }
            _ => None,
        }
    }

    fn item_span(&self, id: ast::ExprId) -> Span {
        match self.exprs[id].kind {
            Ast::Subscript(_, held) => self.exprs[held].span,
            _ => self.exprs[id].span,
        }
    }

    fn yielded_fix(&self) -> Fix {
        let text = |span: Span| self.world.input.sources.text(span);
        let Some((value, last)) = only_returned(self.body) else {
            return Fix::help("an iterator comes only from calling a function that yields");
        };
        let whole = match &self.exprs[value].kind {
            Ast::Call(call) if self.exprs[call.callee].name().is_some_and(|name| **name == *"iter") => {
                call.args.first().copied().unwrap_or(value)
            }
            _ => value,
        };
        let line = format!("yield from {}", text(self.exprs[whole].span));
        if self.world.runs_unseen(self.body) {
            return Fix::unsafe_one(format!("write `{line}`"), vec![Edit { span: last, text: line }]);
        }
        let held = self.world.func(self.id).decl.and_then(|decl| decl.result);
        let item = held.map_or("T", |id| text(self.item_span(id)));
        Fix::help(format!(
            "return a list, as in `-> list[{item}]`: with `{line}` the call runs nothing until the first item is \
             read"
        ))
    }

    fn needs_yield(&mut self, name: &str, span: Span) {
        if self.is_left_open() {
            return;
        }
        let exprs = self.exprs;
        let is_text = |stmt: &ast::Stmt| matches!(stmt.kind, AstStmt::Expr(id) if matches!(exprs[id].kind, Ast::Literal(_)));
        let mut body = self.body.iter().skip_while(|stmt| is_text(stmt));
        let first = body.next().map(|stmt| &stmt.kind);
        let is_waiting = match (first, body.next()) {
            (Some(AstStmt::Return(Some(value))), None) => waits_for_first(exprs, *value),
            (Some(AstStmt::Raise(..)), None) => true,
            _ => false,
        };
        if !is_waiting {
            let text = format!("`{name}` returns an iterator but has no `yield`");
            let fix = self.yielded_fix();
            self.world.error_with(Code::InvalidGenerator, span, text, fix);
        }
    }

    pub(crate) fn iterating(&mut self, id: ast::ExprId) -> Checked<ExprId> {
        if let Some(name) = self.exprs[id].name().filter(|_| self.enum_named(id).is_some()) {
            return self.members_listed(name, self.exprs[id].span);
        }
        self.iterates = Some(id);
        self.expr(id)
    }

    pub(crate) fn unpinned(&mut self, made: ExprId, iterates: bool, span: Span) -> Checked<ExprId> {
        if !iterates && self.scope.unit == 0 && self.world.classes.is_iterator(&self.tree[made].of) {
            return self.world.pinned(span, PINNED);
        }
        Ok(made)
    }

    pub(crate) fn gives(&mut self, made: ExprId, span: Span) -> Checked<StmtKind> {
        let got = self.of(made);
        let name = self.world.func(self.id).name.clone();
        let Some(yields) = self.yields.as_mut() else {
            return self.fail(Code::InvalidSyntax, span, "'yield' outside function");
        };
        let wanted = yields.gives.get_or_insert(got.clone()).clone();
        if wanted.is_unknown() {
            return Err(Failed);
        }
        let Some(value) = self.fitted(made, &wanted) else {
            return self.fail(Code::InvalidReturnType, span, format!("`{name}` yields {wanted}, got {got}"));
        };
        self.may_change();
        Ok(StmtKind::Yield(Some(value), None))
    }

    pub(crate) fn yielded(&mut self, value: Option<ast::ExprId>, span: Span) -> Checked<Vec<StmtKind>> {
        let wanted = self.yields.as_ref().and_then(|yields| yields.gives.clone());
        let Some(value) = value else {
            if wanted == Some(Type::Raw(Arc::new(Type::None))) {
                let none = self.literal(&Literal::None, span)?;
                return Ok(self.lends_out(none, span));
            }
            if let Some(wanted) = wanted.filter(|wanted| *wanted != Type::None && !wanted.is_unknown()) {
                let name = self.world.func(self.id).name.clone();
                let text = format!("`{name}` yields {wanted}, and a bare `yield` gives None");
                return self.fail(Code::InvalidGenerator, span, text);
            }
            let none = self.literal(&Literal::None, span)?;
            return Ok(vec![self.gives(none, span)?]);
        };
        if let Some(Type::Raw(inner)) = &wanted {
            let (inner, span) = ((**inner).clone(), self.exprs[value].span);
            let made = self.expected(value, Some(&inner))?;
            let Some(fitted) = self.fitted(made, &inner) else {
                let (name, got) = (self.world.func(self.id).name.clone(), self.of(made));
                return self.fail(
                    Code::InvalidReturnType,
                    span,
                    format!("`{name}` yields {inner}, got {got}"),
                );
            };
            return Ok(self.lends_out(fitted, span));
        }
        let made = self.expected(value, wanted.as_ref())?;
        Ok(vec![self.gives(made, self.exprs[value].span)?])
    }

    pub(crate) fn yielded_from(&mut self, items: ast::ExprId, span: Span) -> Checked<ExprId> {
        let none = self.literal(&Literal::None, span)?;
        if matches!(self.exprs[items].kind, Ast::Many { how: ast::Many::Each, .. }) {
            let step = self.steps_over(items, span)?;
            let gives = self.gives(step.only()?, span)?;
            let body = wrapped(step.around, vec![gives], span);
            return Ok(self.blocked(body, none, span));
        }
        let source = self.source(items)?;
        let from = source.iterator.and_then(|it| match self.tree[it].kind {
            ExprKind::Local(local) if source.after.is_empty() => Some(local),
            _ => None,
        });
        self.passed_on(source, from, span)
    }

    pub(crate) fn passed_on(
        &mut self,
        mut source: Source,
        from: Option<types::LocalId>,
        span: Span,
    ) -> Checked<ExprId> {
        let none = self.literal(&Literal::None, span)?;
        let (iterator, is_new) = (source.iterator, !source.after.is_empty());
        let result = iterator.and_then(|it| self.world.iterated(&self.of(it))).map(|(_, result)| result);
        if result.as_ref().is_some_and(|result| *result != Type::None) {
            source.after.clear();
        }
        let mut first = match iterator {
            Some(iterator) if !is_new => self.forgets_answer(iterator, span)?,
            _ => Vec::new(),
        };
        let step = self.step_of(source, span);
        let mut gives = if self.asks_wait() {
            self.may_change();
            StmtKind::Yield(None, None)
        } else {
            self.gives(step.only()?, span)?
        };
        if let StmtKind::Yield(_, into) = &mut gives {
            *into = from;
        }
        first.extend(wrapped(step.around, vec![gives], span));
        let body = first;
        let (Some(iterator), Some(_)) = (iterator, result.filter(|result| *result != Type::None)) else {
            return Ok(self.blocked(body, none, span));
        };
        if self.world.iterated(&self.of(iterator)).is_some_and(|(_, result)| result == Type::Never) {
            let never = self.library("fail_unasked", Vec::new(), span)?;
            return Ok(self.blocked(body, never, span));
        }
        let value = self.own_answer(iterator, span)?;
        if is_new {
            return Ok(self.ends_with(body, value, span));
        }
        let choice = self.answer_if_any(iterator, span)?;
        Ok(self.blocked(body, choice, span))
    }

    pub(crate) fn step_of(&mut self, mut source: Source, span: Span) -> Step {
        let gives = source.taken();
        let made = self.joined_up(gives, span);
        Step::over(source, made)
    }

    pub(crate) fn stepper(
        &mut self,
        made: ExprId,
        before: &mut Vec<StmtKind>,
        after: &mut Vec<StmtKind>,
    ) -> ExprId {
        if matches!(self.tree[made].kind, ExprKind::Local(_)) {
            return made;
        }
        let (local, kept) = self.kept(made);
        before.push(StmtKind::Set(local, made));
        after.push(StmtKind::Delete(local));
        kept
    }

    pub(crate) fn step_and_item(&mut self, read: ExprId, span: Span) -> Checked<(ExprId, ExprId)> {
        let (step, given) = (self.method_of(read, "step"), self.method_of(read, "given"));
        let step = self.send(step.ok_or(Failed)?, read, Vec::new(), span)?;
        Ok((step, self.send(given.ok_or(Failed)?, read, Vec::new(), span)?))
    }

    pub(crate) fn iterator_source(&mut self, made: ExprId, span: Span) -> Checked<Source> {
        let (mut before, mut after) = (Vec::new(), Vec::new());
        let read = self.stepper(made, &mut before, &mut after);
        let (test, value) = self.step_and_item(read, span)?;
        let mut source = Source::new(before, test, Gives::One(value));
        (source.after, source.iterator) = (after, Some(read));
        Ok(source)
    }

    pub(crate) fn next_item(&mut self, call: &ast::Call, span: Span) -> Checked<ExprId> {
        let (items, other) = match call.args[..] {
            [items] => (items, None),
            [items, other] => (items, Some(other)),
            _ => return self.miscounted("next", call.args.len(), span),
        };
        let mut first = Vec::new();
        let other = other.map(|id| self.expr(id)).transpose()?;
        let other = other.map(|made| {
            if matches!(self.tree[made].kind, ExprKind::Literal(_) | ExprKind::Local(_)) {
                return made;
            }
            let (local, read) = self.kept(made);
            first.push(StmtKind::Set(local, made));
            read
        });
        let is_read_here = match &self.exprs[items].kind {
            Ast::Many { .. } => true,
            Ast::Call(_) => self.reads_here(items),
            _ => false,
        };
        let made = if is_read_here {
            let mut step = self.steps_over(items, span)?;
            let default = std::mem::replace(&mut first, step.starts());
            first.extend(default);
            self.first_of(step, other, span)?
        } else {
            let made = self.iterating(items)?;
            self.asked_next(made, other, span)?
        };
        Ok(if first.is_empty() { made } else { self.blocked(first, made, span) })
    }

    fn asked_next(&mut self, made: ExprId, other: Option<ExprId>, span: Span) -> Checked<ExprId> {
        let of = self.of(made);
        if let (Some(next), None) = (self.method_of(made, "__next__"), other) {
            return self.send(next, made, Vec::new(), span);
        }
        let is_open = of.class().is_some_and(|class| self.world.classes[class].is_open);
        if other.is_some() && is_open && self.method_of(made, "__next__").is_some() {
            let shown = self.world.input.sources.text(self.tree[made].span);
            let text =
                format!("`next` with a default reads one class, and `{shown}` may be any subclass of {of}");
            let help = "write `next(...)` without the default in a `try`, and catch `StopIteration`";
            return self.fail_with(Code::InvalidGenerator, span, text, Fix::help(help));
        }
        if self.world.iterated(&of).is_none() && self.method_of(made, "__next__").is_none() {
            return self.fail(Code::InvalidCall, span, format!("`next` takes an iterator, got {of}"));
        }
        if let (ExprKind::Local(_), None) = (&self.tree[made].kind, other) {
            let taken = self.method_of(made, "taken").ok_or(Failed)?;
            let forgets = self.forgets_answer(made, span)?;
            let item = self.send(taken, made, Vec::new(), span)?;
            return Ok(if forgets.is_empty() { item } else { self.blocked(forgets, item, span) });
        }
        let source = match self.world.iterated(&of) {
            Some(_) => self.iterator_source(made, span)?,
            None => self.asked_each(made, span, false)?,
        };
        let step = self.step_of(source, span);
        self.first_of(step, other, span)
    }

    fn first_of(&mut self, step: Step, other: Option<ExprId>, span: Span) -> Checked<ExprId> {
        if step.loops() == 0 {
            return self.unsupported("`next` of this", span);
        }
        let item = step.only()?;
        let joined = match other {
            Some(other) => self.one_type(&self.of(item), &self.of(other), span)?,
            None => self.of(item),
        };
        let item = self.fitted(item, &joined).ok_or(Failed)?;
        let local = self.hidden(joined.clone(), span);
        let otherwise = match other {
            Some(other) => StmtKind::Set(local, self.fitted(other, &joined).ok_or(Failed)?),
            None => StmtKind::Expr(self.library("no_more", Vec::new(), span)?),
        };
        let is_deep = step.loops() > 1;
        let (found, no, yes) = self.flag(span);
        let mut inner = vec![StmtKind::Set(local, item), StmtKind::Break];
        if is_deep {
            inner.insert(0, StmtKind::Set(found.0, yes));
        }
        let mut body = wrapped_until(step.around, inner, is_deep.then_some(found.1), span);
        if is_deep {
            body.insert(0, StmtKind::Set(found.0, no));
        }
        for kind in body.iter_mut().rev() {
            if let StmtKind::While(_, _, last) = kind {
                last.push(Stmt { kind: otherwise, span });
                break;
            }
        }
        let read = self.add(ExprKind::Local(local), joined, span);
        Ok(self.blocked(body, read, span))
    }

    pub(crate) fn mapped(&mut self, call: &ast::Call, span: Span) -> Checked<Source> {
        let Some((func, rows)) = call.args.split_first().filter(|(_, rows)| !rows.is_empty()) else {
            return self.miscounted("map", call.args.len(), span);
        };
        let mut source = match rows {
            [items] => self.source(*items)?,
            rows => {
                let rows = ast::Call { args: rows.to_vec(), ..call.clone() };
                self.side_by_side(&rows, span)?
            }
        };
        let values = match source.taken() {
            Gives::Many(all) if rows.len() > 1 => {
                all.into_iter().map(|one| self.joined_up(one, span)).collect()
            }
            gives => vec![self.joined_up(gives, span)],
        };
        source.gives = Gives::One(self.applied(*func, &values, &mut source, span)?);
        source.iterator = None;
        Ok(source)
    }

    pub(crate) fn flag(&mut self, span: Span) -> ((LocalId, ExprId), ExprId, ExprId) {
        let no = self.add(ExprKind::Literal(ast::Literal::Bool(false)), Type::Bool, span);
        let yes = self.add(ExprKind::Literal(ast::Literal::Bool(true)), Type::Bool, span);
        (self.kept(no), no, yes)
    }

    pub(crate) fn sifted(&mut self, call: &ast::Call, span: Span) -> Checked<Source> {
        let [func, items] = call.args[..] else {
            return self.miscounted("filter", call.args.len(), span);
        };
        let mut source = self.source(items)?;
        let before = source.keeps.take();
        let gives = source.taken();
        let item = self.joined_up(gives, span);
        let (local, read) = self.item_held(item);
        let test = if self.is_none(func) { read } else { self.applied(func, &[read], &mut source, span)? };
        let test = self.truth(test)?;
        let starts = vec![self.starts(local, item)];
        source.keeps = Some(match before {
            None => (starts, test),
            Some((first, kept)) => {
                let test = self.blocked(starts, test, span);
                (first, self.add(ExprKind::And(kept, test), Type::Bool, span))
            }
        });
        let some = self.of(read).without(|one| *one == Type::None);
        let read = if self.is_none(func) { self.seen_as(read, some) } else { read };
        source.gives = Gives::One(read);
        source.iterator = None;
        Ok(source)
    }

    fn answer_of(&mut self, func: ast::ExprId, span: Span) -> Checked<ExprId> {
        let exprs = self.exprs;
        if let Ast::Lambda(of) = &exprs[func].kind
            && let ([], [ast::Stmt { kind: AstStmt::Return(Some(value)), .. }]) =
                (&of.params[..], &of.body[..])
        {
            return self.expr(*value);
        }
        self.call(&ast::Call { callee: func, args: Vec::new(), keywords: Vec::new() }, None, span)
    }

    pub(crate) fn asked_until(&mut self, call: &ast::Call, span: Span) -> Checked<Source> {
        let [func, last] = call.args[..] else {
            return self.miscounted("iter", call.args.len(), span);
        };
        let last = self.expr(last)?;
        let (kept, last_read) = self.kept(last);
        let made = self.answer_of(func, span)?;
        let (more, read) = self.until_raised(made, "StopIteration", span)?;
        let test = self.compared(Compare::NotEq, read, last_read, span)?;
        let test = self.add(ExprKind::And(more, test), Type::Bool, span);
        let some = self.of(read).without(|one| *one == Type::None);
        let read = if self.of(last) == Type::None { self.seen_as(read, some) } else { read };
        Ok(Source::new(vec![StmtKind::Set(kept, last)], test, Gives::One(read)))
    }
}
