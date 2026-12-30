use types::syntax::diagnostics::{Code, Span};
use types::syntax::{self as ast, Binary, ExprKind as Ast, Literal, Many};
use types::{ExprId, ExprKind, Stmt, StmtKind, Type};

use crate::context::FnCx;
use crate::data::word;
use crate::sources::{Around, Source, wrapped};
use crate::{Checked, Failed};

#[derive(Clone, Copy, PartialEq, Eq)]
enum Fold {
    Any(bool),
    Sum,
    Best,
    Sorted,
    Made(Many),
    Fixed,
}

const NAMED: [(&str, Fold); 10] = [
    ("any", Fold::Any(true)),
    ("all", Fold::Any(false)),
    ("sum", Fold::Sum),
    ("min", Fold::Best),
    ("max", Fold::Best),
    ("sorted", Fold::Sorted),
    ("list", Fold::Made(Many::List)),
    ("tuple", Fold::Fixed),
    ("set", Fold::Made(Many::Set)),
    ("dict", Fold::Made(Many::Dict)),
];

impl FnCx<'_, '_> {
    pub(crate) fn folded(
        &mut self,
        name: &str,
        call: &ast::Call,
        wanted: Option<&Type>,
        span: Span,
    ) -> Checked<Option<ExprId>> {
        let Some((_, fold)) = NAMED.iter().find(|(known, _)| *known == name) else {
            return Ok(None);
        };
        let Some(items) = call.args.first().copied() else {
            return Ok(None);
        };
        let has_words = !call.keywords.is_empty();
        if *fold == Fold::Fixed {
            return self.fixed(items, wanted, span).map(Some);
        }
        match (fold, call.args.len()) {
            (Fold::Any(stops), 1) => self.any(items, *stops, span).map(Some),
            (Fold::Sum, 1 | 2) => self.sum(items, call, span).map(Some),
            (Fold::Best, count) if count == 1 || has_words => self.best_of(name, call, span).map(Some),
            (Fold::Sorted, 1) => self.sorted(call, wanted, span).map(Some),
            (Fold::Made(how), 1) if !has_words => self.collected(*how, items, wanted, span).map(Some),
            _ => Ok(None),
        }
    }

    fn fixed(&mut self, items: ast::ExprId, wanted: Option<&Type>, span: Span) -> Checked<ExprId> {
        if matches!(self.exprs[items].kind, Ast::Name(_) | Ast::Tuple(_)) {
            let made = self.expr(items)?;
            if matches!(self.of(made), Type::Tuple(_)) || self.world.many_of(&self.of(made)).is_some() {
                return Ok(made);
            }
        }
        let of = wanted.and_then(|wanted| self.world.many_of(wanted));
        let decl = self.world.library_class("list").ok_or(Failed)?;
        let list = of.map(|of| self.world.class_type(decl, vec![of]));
        let list = self.collected(Many::List, items, list.as_ref(), span)?;
        self.many_from(list, span)
    }

    pub(crate) fn blocked(&mut self, body: Vec<StmtKind>, value: ExprId, span: Span) -> ExprId {
        let body = body.into_iter().map(|kind| Stmt { kind, span }).collect();
        let of = self.of(value);
        self.add(ExprKind::Block(body, value), of, span)
    }

    fn any(&mut self, items: ast::ExprId, stops: bool, span: Span) -> Checked<ExprId> {
        let step = self.steps_over(items, span)?;
        let test = self.truth(step.only()?)?;
        let test = if stops { test } else { self.not(test, span) };
        let found = self.add(ExprKind::Literal(Literal::Bool(!stops)), Type::Bool, span);
        let (local, read) = self.kept(found);
        let then = self.add(ExprKind::Literal(Literal::Bool(stops)), Type::Bool, span);
        let hit = [StmtKind::Set(local, then), StmtKind::Break];
        let hit = hit.into_iter().map(|kind| Stmt { kind, span }).collect();
        let is_deep = step.loops() > 1;
        if is_deep {
            return self.unsupported("`any` or `all` over two loops", span);
        }
        let mut body = vec![StmtKind::Set(local, found)];
        body.extend(wrapped(step.around, vec![StmtKind::If(test, hit, Vec::new())], span));
        Ok(self.blocked(body, read, span))
    }

    fn sum(&mut self, items: ast::ExprId, call: &ast::Call, span: Span) -> Checked<ExprId> {
        let step = self.steps_over(items, span)?;
        let item = step.only()?;
        let of = self.of(item);
        let start = match call.args.get(1).copied().or(word(call, "start")) {
            Some(start) => self.expr(start)?,
            None => self.literal_int(0, span),
        };
        let start = self.widened(start, &of);
        let (total, read) = self.kept(start);
        let more = self.combined(Binary::Add, read, item, span)?;
        if self.of(more) != self.of(start) {
            let text =
                format!("`sum` starts with {}, but adding {of} gives {}", self.of(start), self.of(more));
            return self.fail(Code::InvalidArgumentType, span, text);
        }
        let mut body = vec![StmtKind::Set(total, start)];
        body.extend(wrapped(step.around, vec![StmtKind::Set(total, more)], span));
        Ok(self.blocked(body, read, span))
    }

    fn sorted(&mut self, call: &ast::Call, wanted: Option<&Type>, span: Span) -> Checked<ExprId> {
        let mut step = self.steps_over(call.args[0], span)?;
        let turned = self.turned_by(call, span)?;
        let (turner, turns) = self.kept(turned);
        let set = StmtKind::Set(turner, turned);
        let first = match step.around.first_mut() {
            Some(Around::Loop { before, .. }) => {
                before.push(set);
                Vec::new()
            }
            _ => vec![set],
        };
        let list = self.gathered(Many::List, step, wanted, span)?;
        let (local, read) = self.kept(list);
        let sorts = self.put_in_order(read, turns, call, span)?;
        let mut body = first;
        body.push(StmtKind::Set(local, list));
        body.extend(sorts);
        Ok(self.blocked(body, read, span))
    }

    pub(crate) fn sorts(&mut self, list: ExprId, call: &ast::Call, span: Span) -> Checked<Vec<StmtKind>> {
        let mut first = Vec::new();
        let mut list = list;
        if self.spot(list).is_none() {
            let (local, read) = self.lent(list);
            first.push(self.starts(local, list));
            list = read;
        }
        let turned = self.turned_by(call, span)?;
        let (turner, turns) = self.kept(turned);
        first.push(StmtKind::Set(turner, turned));
        first.extend(self.put_in_order(list, turns, call, span)?);
        Ok(first)
    }

    fn turned_by(&mut self, call: &ast::Call, span: Span) -> Checked<ExprId> {
        match word(call, "reverse") {
            Some(turned) => self.condition(turned),
            None => Ok(self.add(ExprKind::Literal(Literal::Bool(false)), Type::Bool, span)),
        }
    }

    fn put_in_order(
        &mut self,
        list: ExprId,
        turned: ExprId,
        call: &ast::Call,
        span: Span,
    ) -> Checked<Vec<StmtKind>> {
        let key = word(call, "key").filter(|key| !self.is_none(*key));
        let Some(key) = key else {
            return Ok(vec![StmtKind::Expr(self.asked_of(list, "sort", vec![turned], span)?)]);
        };
        let (mut body, keys) = self.keys_of(list, key, span)?;
        let order = self.asked_of(keys, "sorted_order", vec![turned], span)?;
        body.push(StmtKind::Expr(self.asked_of(list, "arrange", vec![order], span)?));
        Ok(body)
    }

    fn asked_of(&mut self, of: ExprId, name: &str, args: Vec<ExprId>, span: Span) -> Checked<ExprId> {
        let Some(func) = self.method_of(of, name) else {
            let text = format!("cannot put {} in order", self.of(of));
            return self.fail(Code::UnsupportedOperator, span, text);
        };
        self.send(func, of, args, span)
    }

    fn keys_of(&mut self, list: ExprId, key: ast::ExprId, span: Span) -> Checked<(Vec<StmtKind>, ExprId)> {
        let mut source = self.object_source(list, span)?;
        let gives = source.taken();
        let item = self.joined_up(gives, span);
        let made = self.applied(key, item, &mut source, span)?;
        let step = crate::displays::Step::over(source, made);
        let keys = self.filled(Many::List, vec![step], Vec::new(), span)?;
        let (local, read) = self.kept(keys);
        Ok((vec![StmtKind::Set(local, keys)], read))
    }

    fn early(&mut self, made: ExprId, source: &mut Source) -> ExprId {
        if self.spot(made).is_some() {
            return made;
        }
        let (local, read) = self.lent(made);
        source.before.push(self.starts(local, made));
        read
    }

    pub(crate) fn applied(
        &mut self,
        func: ast::ExprId,
        value: ExprId,
        source: &mut Source,
        span: Span,
    ) -> Checked<ExprId> {
        let exprs = self.exprs;
        if let Ast::Lambda(made) = &exprs[func].kind
            && let Some(body) = made.answer()
        {
            let [param] = made.params.as_slice() else {
                return self.fail(
                    Code::InvalidArguments,
                    exprs[func].span,
                    "this function takes one argument",
                );
            };
            let names = self.names.clone();
            let (local, _) = self.lent(value);
            self.names.insert(param.name.clone(), local);
            let made = self.expr(body);
            self.names = names;
            let made = made?;
            let of = self.of(made);
            return Ok(self.add(ExprKind::Set(local, value, made), of, span));
        }
        if let Ast::Attribute(of, name) = &exprs[func].kind
            && !matches!(&exprs[*of].kind, Ast::Name(class) if self.names.contains_key(class))
            && let Some(method) = self.method_of(value, name)
        {
            return self.send(method, value, Vec::new(), span);
        }
        if let Some(aim) = self.aimed_at(func, None)? {
            let mut args: Vec<ExprId> = aim.front.iter().map(|(one, _)| self.early(*one, source)).collect();
            args.push(value);
            return self.aimed(&aim.target, args, span);
        }
        let held = self.expr(func)?;
        let held = self.early(held, source);
        if let Some(class) = self.of(held).class()
            && let Some(calls) = self.world.method(class, crate::functions::CALLS)
        {
            return self.send(calls, held, vec![value], span);
        }
        self.unsupported("this function as a value", exprs[func].span)
    }

    fn best_of(&mut self, name: &str, call: &ast::Call, span: Span) -> Checked<ExprId> {
        let (key, other) = (word(call, "key").filter(|key| !self.is_none(*key)), word(call, "default"));
        let list = match call.args.as_slice() {
            [only] => match &self.exprs[*only].kind {
                Ast::Many { .. } | Ast::Call(_) => self.collected(Many::List, *only, None, span)?,
                _ => {
                    let made = self.expr(*only)?;
                    match self.method_of(made, "best_at") {
                        Some(_) => made,
                        None => self.collected(Many::List, *only, None, span)?,
                    }
                }
            },
            all => {
                let rows: Vec<Vec<ast::ExprId>> = all.iter().map(|one| vec![*one]).collect();
                self.listed(Many::List, &rows, None, span)?
            }
        };
        self.best_in(list, name, (key, other), span)
    }

    pub(crate) fn best_in(
        &mut self,
        list: ExprId,
        name: &str,
        (key, other): (Option<ast::ExprId>, Option<ast::ExprId>),
        span: Span,
    ) -> Checked<ExprId> {
        let (local, read) = self.lent(list);
        let mut body = vec![self.starts(local, list)];
        let keys = match key {
            Some(key) => {
                let (more, keys) = self.keys_of(read, key, span)?;
                body.extend(more);
                keys
            }
            None => read,
        };
        let largest = self.add(ExprKind::Literal(Literal::Bool(name == "max")), Type::Bool, span);
        let at = self.asked_of(keys, "best_at", vec![largest], span)?;
        let (place, at_read) = self.kept(at);
        body.push(StmtKind::Set(place, at));
        let best = self.asked_of(read, "at_spot", vec![at_read], span)?;
        let Some(other) = other else {
            let text = self.text_literal(name, span);
            let fails = self.library("fail_empty", vec![at_read, text], span)?;
            body.push(StmtKind::Expr(fails));
            return Ok(self.blocked(body, best, span));
        };
        let other = self.expr(other)?;
        let joined = self.one_type(&self.of(best), &self.of(other), span)?;
        let zero = self.literal_int(0, span);
        let test = self.add(ExprKind::Compare(ast::Compare::Less, at_read, zero), Type::Bool, span);
        let (best, other) =
            (self.fitted(best, &joined).ok_or(Failed)?, self.fitted(other, &joined).ok_or(Failed)?);
        let choice = self.add(ExprKind::Choice(test, other, best), joined, span);
        Ok(self.blocked(body, choice, span))
    }
}
