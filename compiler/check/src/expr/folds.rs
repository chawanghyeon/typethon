use types::syntax::diagnostics::{Code, Fix, Span};
use types::syntax::{self as ast, Binary, ExprKind as Ast, Literal, Many};
use types::{ExprId, ExprKind, FuncType, Mode, Stmt, StmtKind, Type};

use crate::context::FnCx;
use crate::expr::displays::Step;
use crate::stmt::sources::{Around, Source, wrapped, wrapped_until};
use crate::{Checked, Failed};
use declare::class::data::word;
use declare::name::names::{classes, functions, methods};

#[derive(Clone, Copy, PartialEq, Eq)]
enum Fold {
    Any(bool),
    Sum,
    Best,
    Sorted,
    Made(Many),
    Fixed,
    Frozen,
    Bytes,
    ByteArray,
}

const NAMED: [(&str, Fold); 13] = [
    ("any", Fold::Any(true)),
    ("all", Fold::Any(false)),
    ("sum", Fold::Sum),
    ("min", Fold::Best),
    ("max", Fold::Best),
    ("sorted", Fold::Sorted),
    ("list", Fold::Made(Many::List)),
    ("tuple", Fold::Fixed),
    ("frozenset", Fold::Frozen),
    ("bytes", Fold::Bytes),
    ("bytearray", Fold::ByteArray),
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
        let known = NAMED.iter().find(|(known, _)| *known == name);
        let Some((_, fold)) = known else {
            return Ok(None);
        };
        let Some(items) = call.args.first().copied() else {
            return self.made_empty(fold, call, wanted, span);
        };
        let has_words = !call.keywords.is_empty();
        if let Some(whole) = self.whole_made(fold, (items, call), wanted, span) {
            return whole.map(Some);
        }
        match (fold, call.args.len()) {
            (Fold::Any(stops), 1) => self.any(items, *stops, span).map(Some),
            (Fold::Sum, 1 | 2) => self.sum(items, call, span).map(Some),
            (Fold::Best, count) if count == 1 || has_words => self.best_of(name, call, span).map(Some),
            (Fold::Sorted, 1) => self.sorted(call, wanted, span).map(Some),
            (Fold::Made(how), 1) if !has_words => self.collected(*how, items, wanted, span).map(Some),
            (Fold::Made(Many::Dict), 1) => self.dict_and_words((items, call), wanted, span),
            _ => Ok(None),
        }
    }

    fn whole_made(
        &mut self,
        fold: &Fold,
        (items, call): (ast::ExprId, &ast::Call),
        wanted: Option<&Type>,
        span: Span,
    ) -> Option<Checked<ExprId>> {
        match fold {
            Fold::Fixed => Some(self.fixed(items, wanted, span)),
            Fold::Frozen if self.scope.in_program() => Some(self.frozen(items, wanted, span)),
            Fold::Bytes if self.scope.in_program() => Some(self.bytes_of(items, call, span)),
            Fold::ByteArray if self.scope.in_program() => Some(self.bytearray_of(items, call, span)),
            _ => None,
        }
    }

    fn made_empty(
        &mut self,
        fold: &Fold,
        call: &ast::Call,
        wanted: Option<&Type>,
        span: Span,
    ) -> Checked<Option<ExprId>> {
        match fold {
            _ if !self.scope.in_program() => Ok(None),
            Fold::Made(Many::Dict) => self.dict_by_words(call, wanted, span).map(Some),
            _ if !call.keywords.is_empty() => Ok(None),
            Fold::Made(how) => self.listed(*how, &[], wanted, span).map(Some),
            Fold::Fixed => Ok(Some(self.tuple_made(Vec::new(), span))),
            Fold::Frozen => {
                let hint = self.hints.get(&span.start).cloned();
                let held = self.held_by(wanted.or(hint.as_ref()), "frozenset");
                let decl = self.world.library_class(classes::SET).ok_or(Failed)?;
                let of =
                    Some(held).filter(|held| !held.is_empty()).map(|held| self.world.class_type(decl, held));
                let set = self.listed(Many::Set, &[], of.as_ref(), span)?;
                self.made_frozen(set, span).map(Some)
            }
            _ => Ok(None),
        }
    }

    fn dict_by_words(&mut self, call: &ast::Call, wanted: Option<&Type>, span: Span) -> Checked<ExprId> {
        let rows = self.rows_by_words(call, span)?;
        self.listed(Many::Dict, &rows, wanted, span)
    }

    fn dict_and_words(
        &mut self,
        (items, call): (ast::ExprId, &ast::Call),
        wanted: Option<&Type>,
        span: Span,
    ) -> Checked<Option<ExprId>> {
        if !self.scope.in_program() {
            return Ok(None);
        }
        let rows = self.rows_by_words(call, span)?;
        if !self.is_table(items) && !self.is_mapping(items) {
            let text = "`dict` takes words beside another dict, not beside pairs";
            let help = Fix::help("write `{**dict(pairs), \"name\": value}`");
            return self.fail_with(Code::InvalidCall, span, text, help);
        }
        let rows: Vec<_> = std::iter::once(vec![items]).chain(rows).collect();
        self.listed(Many::Dict, &rows, wanted, span).map(Some)
    }

    pub(crate) fn rows_by_words(&mut self, call: &ast::Call, span: Span) -> Checked<Vec<Vec<ast::ExprId>>> {
        let row = |one: &ast::Keyword| one.word.map(|word| vec![word, one.value]);
        let Some(rows) = call.keywords.iter().map(row).collect::<Option<Vec<_>>>() else {
            let text = "`dict(name=value, **other)` stops in CPython where a name stands in both";
            let help = Fix::help("write the display `{\"name\": value, **other}`, where the later one wins");
            return self.fail_with(Code::InvalidCall, span, text, help);
        };
        Ok(rows)
    }

    fn made_frozen(&mut self, set: ExprId, span: Span) -> Checked<ExprId> {
        let (_, args) = self.class_args(set)?;
        let func = self.world.library_for(functions::FROZEN, args)?;
        let result = self.result_of(func, span)?;
        Ok(self.add(ExprKind::Call(func, vec![set]), result, span))
    }

    fn fixed(&mut self, items: ast::ExprId, wanted: Option<&Type>, span: Span) -> Checked<ExprId> {
        if matches!(self.exprs[items].kind, Ast::Name(_) | Ast::Tuple(_)) {
            let made = self.expr(items)?;
            if matches!(self.of(made), Type::Tuple(_)) || self.world.many_of(&self.of(made)).is_some() {
                return Ok(made);
            }
        }
        let list = self.list_for(wanted)?;
        let list = self.collected(Many::List, items, list.as_ref(), span)?;
        self.many_from(list, span)
    }

    fn frozen(&mut self, items: ast::ExprId, wanted: Option<&Type>, span: Span) -> Checked<ExprId> {
        if matches!(self.exprs[items].kind, Ast::Name(_)) {
            let made = self.expr(items)?;
            if self.method_of(made, methods::THAWED).is_some() {
                return Ok(made);
            }
        }
        let decl = self.world.library_class(classes::SET).ok_or(Failed)?;
        let held = self.held_by(wanted, classes::FROZENSET);
        let of = Some(held).filter(|held| !held.is_empty()).map(|held| self.world.class_type(decl, held));
        let set = match (&self.exprs[items].kind, &of) {
            (Ast::Set(_), Some(_)) => self.expected(items, of.as_ref())?,
            _ => self.collected(Many::Set, items, of.as_ref(), span)?,
        };
        self.made_frozen(set, span)
    }

    pub(crate) fn blocked(&mut self, body: Vec<StmtKind>, value: ExprId, span: Span) -> ExprId {
        let body = body.into_iter().map(|kind| Stmt { kind, span }).collect();
        let value = self.held_as_lent(value).map_or(value, |(_, raw)| raw);
        let of = self.of(value);
        self.add(ExprKind::Block(body, value), of, span)
    }

    fn any(&mut self, items: ast::ExprId, stops: bool, span: Span) -> Checked<ExprId> {
        let step = self.steps_over(items, span)?;
        let test = self.truth(step.only()?)?;
        self.found_by(step, test, stops, span)
    }

    pub(super) fn found_by(&mut self, step: Step, test: ExprId, stops: bool, span: Span) -> Checked<ExprId> {
        let test = if stops { test } else { self.not(test, span) };
        let found = self.add(ExprKind::Literal(Literal::Bool(!stops)), Type::Bool, span);
        let (local, read) = self.kept(found);
        let then = self.add(ExprKind::Literal(Literal::Bool(stops)), Type::Bool, span);
        let hit = [StmtKind::Set(local, then), StmtKind::Break];
        let hit = hit.into_iter().map(|kind| Stmt { kind, span }).collect();
        let done = if stops { read } else { self.not(read, span) };
        let mut body = vec![StmtKind::Set(local, found)];
        let inner = vec![StmtKind::If(test, hit, Vec::new())];
        body.extend(wrapped_until(step.around, inner, Some(done), span));
        Ok(self.blocked(body, read, span))
    }

    fn needs_start(&self, of: &Type) -> bool {
        self.scope.in_program() && *of == Type::Float
    }

    fn no_start(&mut self, of: &Type, call: &ast::Call, span: Span) -> Checked<ExprId> {
        let text =
            format!("a {of} sum needs a start, like `sum(xs, 0.0)`; CPython gives the int 0 for no items");
        let edits = self.given_last(call, span, "0.0");
        let fix = Fix::unsafe_one("give the start: `0.0`", edits);
        self.fail_with(Code::InvalidArgumentType, span, text, fix)
    }

    fn sum(&mut self, items: ast::ExprId, call: &ast::Call, span: Span) -> Checked<ExprId> {
        let step = self.steps_over(items, span)?;
        let item = step.only()?;
        let item = self.counts(item);
        let of = self.of(item);
        self.must_add(&of, items, span)?;
        let start = match call.args.get(1).copied().or(word(call, "start")) {
            Some(start) => self.expr(start)?,
            None if self.needs_start(&of) => return self.no_start(&of, call, span),
            None => self.literal_int(0, span),
        };
        let start = self.widened(start, &of);
        let start = match &of {
            Type::Union(all) if all.iter().all(Type::is_number) => self.fitted(start, &of).ok_or(Failed)?,
            _ => start,
        };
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
        let list = self.key_kept(list, &mut first);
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
            let is_method = matches!(self.exprs[call.callee].kind, Ast::Attribute(..));
            self.must_order(list, (if is_method { "sort" } else { "sorted" }, call), span)?;
            return Ok(vec![StmtKind::Expr(self.asked_of(list, methods::SORT, vec![turned], span)?)]);
        };
        let (mut body, keys) = self.keys_of(list, key, span)?;
        self.must_order_keys(keys, key)?;
        let order = self.asked_of(keys, methods::SORTED_ORDER, vec![turned], span)?;
        body.push(StmtKind::Expr(self.asked_of(list, methods::ARRANGE, vec![order], span)?));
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
        let made = self.applied(key, &[item], &mut source, span)?;
        let step = crate::expr::displays::Step::over(source, made);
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
        values: &[ExprId],
        source: &mut Source,
        span: Span,
    ) -> Checked<ExprId> {
        let exprs = self.exprs;
        if let Ast::Lambda(made) = &exprs[func].kind
            && let Some(body) = made.answer()
        {
            return self.lambda_applied((&made.params, body), values, func, span);
        }
        if let Ast::Attribute(of, name) = &exprs[func].kind
            && !matches!(&exprs[*of].kind, Ast::Name(class) if self.names.contains_key(class))
            && let Some(method) = self.method_of(values[0], name)
        {
            return self.send(method, values[0], values[1..].to_vec(), span);
        }
        if let Some(made) = self.looked_up(func, values, source)? {
            return Ok(made);
        }
        let params = values.iter().map(|one| (Mode::Read, self.of(*one))).collect();
        let given = self.binder(func).map(|_| FuncType { params, result: Type::Unknown });
        if let Some(aim) = self.aimed_at(func, given.as_ref())? {
            let mut args: Vec<ExprId> = aim.front.iter().map(|(one, _)| self.early(*one, source)).collect();
            args.extend(values);
            return self.aimed(&aim.target, args, span);
        }
        let held = self.expr(func)?;
        let held = self.early(held, source);
        if let Some(class) = self.of(held).class()
            && let Some(calls) = self.world.method(class, declare::func::functions::CALLS)
        {
            return self.send(calls, held, values.to_vec(), span);
        }
        self.no_key_function(held, exprs[func].span)
    }

    fn looked_up(
        &mut self,
        func: ast::ExprId,
        values: &[ExprId],
        source: &mut Source,
    ) -> Checked<Option<ExprId>> {
        if let Some(made) = self.gathered_again(func, values, self.exprs[func].span)? {
            return Ok(Some(made));
        }
        let ast::Expr { kind: Ast::Attribute(of, name), span } = &self.exprs[func] else { return Ok(None) };
        let ([key], "get") = (values, &**name) else { return Ok(None) };
        if !self.is_table(*of) {
            return Ok(None);
        }
        let held = self.expr(*of)?;
        let held = self.early(held, source);
        self.sent_one(held, methods::KNOWN_VALUE, *key, *span)
    }

    fn lambda_applied(
        &mut self,
        (params, body): (&[ast::Param], ast::ExprId),
        values: &[ExprId],
        func: ast::ExprId,
        span: Span,
    ) -> Checked<ExprId> {
        if params.len() != values.len() {
            let text = match values.len() {
                1 => "this function takes one argument".to_owned(),
                count => format!("this function takes {count} arguments"),
            };
            return self.fail(Code::InvalidArguments, self.exprs[func].span, text);
        }
        let names = self.names.clone();
        let mut kept = Vec::new();
        for (param, value) in params.iter().zip(values) {
            let (local, _) = self.lent(*value);
            self.names.insert(param.name.clone(), local);
            kept.push((local, *value));
        }
        let made = self.expr(body);
        self.names = names;
        Ok(self.after_all(kept, made?, span))
    }

    fn best_of(&mut self, name: &str, call: &ast::Call, span: Span) -> Checked<ExprId> {
        let (key, other) = (word(call, "key").filter(|key| !self.is_none(*key)), word(call, "default"));
        let is_other = |word: &&ast::Keyword| !matches!(word.name.as_deref(), Some("key" | "default"));
        if let Some(word) = call.keywords.iter().find(is_other) {
            let text = format!("`{name}` takes only the `key` or the `default` keyword");
            return self.fail(Code::InvalidArguments, self.exprs[word.value].span, text);
        }
        let list = match call.args.as_slice() {
            [only] => match &self.exprs[*only].kind {
                Ast::Many { .. } | Ast::Call(_) => self.collected(Many::List, *only, None, span)?,
                _ => {
                    let made = self.expr(*only)?;
                    match self.method_of(made, methods::BEST_AT) {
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
        let at = call.args.first().map_or(span, |items| self.told_at(*items, span));
        self.best_in(list, name, (key, other), if key.is_none() { at } else { span })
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
                self.must_order_keys(keys, key)?;
                keys
            }
            None => {
                self.must_have_best(read, name, span)?;
                read
            }
        };
        let largest = self.add(ExprKind::Literal(Literal::Bool(name == "max")), Type::Bool, span);
        let at = self.asked_of(keys, methods::BEST_AT, vec![largest], span)?;
        let (place, at_read) = self.kept(at);
        body.push(StmtKind::Set(place, at));
        let best = self.asked_of(read, methods::AT_SPOT, vec![at_read], span)?;
        let Some(other) = other else {
            let text = self.text_literal(name, span);
            let fails = self.library(functions::FAIL_EMPTY, vec![at_read, text], span)?;
            body.push(StmtKind::Expr(fails));
            return Ok(self.blocked(body, best, span));
        };
        let other = self.expr(other)?;
        let joined = self.one_type(&self.of(best), &self.of(other), span)?;
        let joined = self.joined_sides([best, other], joined);
        let zero = self.literal_int(0, span);
        let test = self.add(ExprKind::Compare(ast::Compare::Less, at_read, zero), Type::Bool, span);
        let (best, other) =
            (self.fitted(best, &joined).ok_or(Failed)?, self.fitted(other, &joined).ok_or(Failed)?);
        let choice = self.add(ExprKind::Choice(test, other, best), joined, span);
        Ok(self.blocked(body, choice, span))
    }
}
