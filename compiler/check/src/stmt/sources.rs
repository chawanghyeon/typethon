use std::collections::BTreeSet;
use types::syntax::diagnostics::{Code, Edit, Fix, Span, large};
use types::syntax::{self as ast, Binary, Compare, ExprKind as Ast, Literal};
use types::{ExprId, ExprKind, FuncId, LocalId, Stmt, StmtKind, Type};

use crate::context::FnCx;
use crate::{Checked, Failed};
use declare::name::names::{classes, functions, methods};

#[derive(Default)]
pub(crate) struct Reading {
    pub(crate) displays: BTreeSet<u32>,
    pub(crate) keeps: bool,
    pub(crate) is_used: bool,
    pub(crate) changed: Option<ast::ExprId>,
    pub(crate) members: BTreeSet<u32>,
}

pub(crate) enum Gives {
    One(ExprId),
    Many(Vec<Self>),
}

pub(crate) struct Source {
    pub(crate) before: Vec<StmtKind>,
    pub(crate) test: ExprId,
    pub(crate) gives: Gives,
    pub(crate) keeps: Option<(Vec<StmtKind>, ExprId)>,
    pub(crate) after: Vec<StmtKind>,
    pub(crate) iterator: Option<ExprId>,
}

impl Source {
    pub(crate) fn taken(&mut self) -> Gives {
        std::mem::replace(&mut self.gives, Gives::Many(Vec::new()))
    }

    pub(crate) fn new(before: Vec<StmtKind>, test: ExprId, gives: Gives) -> Self {
        Self { before, test, gives, keeps: None, after: Vec::new(), iterator: None }
    }
}

pub(crate) enum Around {
    Loop { before: Vec<StmtKind>, test: ExprId, binds: Vec<StmtKind>, after: Vec<StmtKind> },
    If(ExprId),
    Do(Vec<StmtKind>),
}

pub(crate) fn wrapped(around: Vec<Around>, inner: Vec<StmtKind>, span: Span) -> Vec<StmtKind> {
    wrapped_until(around, inner, None, span)
}

pub(crate) fn wrapped_until(
    around: Vec<Around>,
    inner: Vec<StmtKind>,
    done: Option<ExprId>,
    span: Span,
) -> Vec<StmtKind> {
    let all = |kinds: Vec<StmtKind>| kinds.into_iter().map(|kind| Stmt { kind, span }).collect::<Vec<_>>();
    let outermost = around.iter().position(|one| matches!(one, Around::Loop { .. }));
    around.into_iter().enumerate().rev().fold(inner, |inner, (at, one)| match one {
        Around::Do(mut first) => {
            first.extend(inner);
            first
        }
        Around::If(test) => vec![StmtKind::If(test, all(inner), Vec::new())],
        Around::Loop { mut before, test, mut binds, after } => {
            binds.extend(inner);
            before.push(StmtKind::While(test, all(binds), Vec::new()));
            before.extend(after);
            let done = done.filter(|_| Some(at) != outermost);
            before.extend(done.map(|done| StmtKind::If(done, all(vec![StmtKind::Break]), Vec::new())));
            before
        }
    })
}

impl Source {
    pub(crate) fn around(self, more: Vec<StmtKind>) -> Vec<Around> {
        let (mut binds, test) = self.keeps.map_or((Vec::new(), None), |(first, test)| (first, Some(test)));
        let mut inner = more;
        if test.is_none() {
            binds.append(&mut inner);
        }
        let first = Around::Loop { before: self.before, test: self.test, binds, after: self.after };
        let mut around = vec![first];
        around.extend(test.map(Around::If));
        if !inner.is_empty() {
            around.push(Around::Do(inner));
        }
        around
    }
}

impl FnCx<'_, '_> {
    pub(crate) fn starts(&mut self, local: LocalId, value: ExprId) -> StmtKind {
        if self.is_borrowed(local) {
            self.origins.entry(local).or_default().push(value);
            StmtKind::Refer(local, value)
        } else {
            StmtKind::Set(local, value)
        }
    }

    pub(crate) fn known_call(&self, id: ast::ExprId) -> Option<(&'static str, &ast::Call)> {
        let Ast::Call(call) = &self.exprs[id].kind else {
            return None;
        };
        let names = ["range", "enumerate", "zip", "reversed", "map", "filter", "iter"];
        names.into_iter().find(|name| self.is_builtin(call.callee, name)).map(|name| (name, call))
    }

    pub(crate) fn source_beside(&mut self, id: ast::ExprId) -> Checked<Source> {
        self.looped = Some(self.exprs[id].span);
        self.source(id)
    }

    pub(crate) fn source(&mut self, id: ast::ExprId) -> Checked<Source> {
        let span = self.exprs[id].span;
        if let Some((name, call)) = self.known_call(id) {
            let call = call.clone();
            return self.called_source(name, &call, span);
        }
        if let Some((of, name)) = self.viewed(id) {
            let made = self.expr(of)?;
            let is_held = self.exprs[of].name().is_some_and(|name| name.starts_with('$'));
            if is_held && self.of(made).class().is_some_and(|class| self.is_own_kind(class)) {
                return self.unsupported(&format!("`{name}()` of this kept in a variable"), span);
            }
            if let Some(list) = self.key_entries(made, &name, span)? {
                return self.object_source(list, span);
            }
            if self.method_of(made, methods::VALUE_AT).is_some() {
                return self.entries(made, &name, span);
            }
        }
        if let Some(found) = self.enum_named(id) {
            return self.each_member(found, span);
        }
        if let Ast::Many { how: ast::Many::Each, made, over, .. } = &self.exprs[id].kind {
            return self.expressed(*made, over, span);
        }
        if self.reading.changed != Some(id) {
            self.only_reads(id);
        }
        let made = self.iterating(id)?;
        self.drained(made, span)
    }

    fn is_own_kind(&self, class: types::ClassId) -> bool {
        self.world.class_decls[self.world.infos[large(class.0)].decl].in_program()
    }

    fn only_reads(&mut self, id: ast::ExprId) {
        match &self.exprs[id].kind {
            Ast::List(_) if !self.reading.keeps => {
                self.reading.displays.insert(self.exprs[id].span.start);
            }
            Ast::Binary(Binary::Add, left, right) => {
                [*left, *right].into_iter().for_each(|id| self.only_reads(id))
            }
            _ => {}
        }
    }

    fn called_source(&mut self, name: &str, call: &ast::Call, span: Span) -> Checked<Source> {
        match name {
            "range" => self.range_source(&call.args, span),
            "enumerate" => self.numbered(call, span),
            "zip" => self.side_by_side(call, span),
            "map" => self.mapped(call, span),
            "filter" => self.sifted(call, span),
            "iter" if call.args.len() == 1 => self.source(call.args[0]),
            "iter" => self.asked_until(call, span),
            _ => self.turned(call, span),
        }
    }

    pub(crate) fn reads_here(&self, id: ast::ExprId) -> bool {
        let is_view = match &self.exprs[id].kind {
            Ast::Call(call) => matches!(&self.exprs[call.callee].kind,
                Ast::Attribute(_, name) if matches!(&**name, "items" | "keys" | "values")),
            _ => false,
        };
        is_view
            || self.known_call(id).is_some()
            || matches!(self.exprs[id].kind, Ast::Many { how: ast::Many::Each, .. })
    }

    fn range_source(&mut self, args: &[ast::ExprId], span: Span) -> Checked<Source> {
        let [start, stop, step] = self.range_ends(args, span)?;
        let (mut before, mut read) = (Vec::new(), Vec::new());
        for value in [start, stop, step] {
            let (local, again) = self.kept(value);
            before.push(StmtKind::Set(local, value));
            read.push(again);
        }
        let count = self.library(functions::RANGE_LENGTH, read.clone(), span)?;
        let (kept, count_read) = self.kept(count);
        before.push(StmtKind::Set(kept, count));
        let (at, first, read_at) = self.places(span);
        before.push(first);
        let test = self.add(ExprKind::Compare(Compare::Less, read_at, count_read), Type::Bool, span);
        let test = self.stepped(at, 1, test, span);
        let value = self.library(functions::RANGE_AT, vec![read[0], read_at, read[2]], span)?;
        Ok(Source::new(before, test, Gives::One(value)))
    }

    pub(crate) fn counter_from(&mut self, start: i64, span: Span) -> (LocalId, StmtKind) {
        let local = self.hidden(Type::Int, span);
        let start = self.literal_int(start, span);
        (local, StmtKind::Set(local, start))
    }

    pub(crate) fn places(&mut self, span: Span) -> (LocalId, StmtKind, ExprId) {
        let (local, start) = self.counter_from(-1, span);
        (local, start, self.add(ExprKind::Local(local), Type::Int, span))
    }

    pub(crate) fn stepped(&mut self, local: LocalId, by: i64, then: ExprId, span: Span) -> ExprId {
        let read = self.add(ExprKind::Local(local), Type::Int, span);
        let by = self.literal_int(by, span);
        let next = self.add(ExprKind::Binary(Binary::Add, read, by), Type::Int, span);
        let of = self.of(then);
        self.add(ExprKind::Set(local, next, then), of, span)
    }

    fn numbered(&mut self, call: &ast::Call, span: Span) -> Checked<Source> {
        let named = |name: &str| call.keywords.iter().find(|word| word.name.as_deref() == Some(name));
        let (word, items) = (named("start"), named("iterable").map(|word| word.value));
        let args: Vec<ast::ExprId> = items.into_iter().chain(call.args.iter().copied()).collect();
        let (items, start) = match (args.as_slice(), word) {
            ([items], None) => (*items, None),
            ([items, start], None) => (*items, Some(*start)),
            ([items], Some(start)) => (*items, Some(start.value)),
            _ => {
                return self.fail(
                    Code::InvalidArguments,
                    span,
                    "`enumerate` takes what it counts and a `start`",
                );
            }
        };
        let mut source = self.unsifted(items)?;
        source.iterator = None;
        let start = match start {
            Some(start) => self.numbers("enumerate", &[start])?.first().copied().ok_or(Failed)?,
            None => self.literal_int(0, span),
        };
        let one = self.literal_int(1, span);
        let first = self.add(ExprKind::Binary(Binary::Sub, start, one), Type::Int, span);
        let (at, read) = self.kept(first);
        source.before.push(StmtKind::Set(at, first));
        let yes = self.add(ExprKind::Literal(Literal::Bool(true)), Type::Bool, span);
        let counted = self.stepped(at, 1, yes, span);
        source.test = self.add(ExprKind::And(source.test, counted), Type::Bool, span);
        source.gives = Gives::Many(vec![Gives::One(read), source.gives]);
        Ok(source)
    }

    fn is_strict(&mut self, call: &ast::Call, span: Span) -> Checked<bool> {
        Ok(match call.keywords.as_slice() {
            [] => false,
            [word] if word.name.as_deref() == Some("strict") => match self.exprs[word.value].kind {
                Ast::Literal(Literal::Bool(strict)) => strict,
                _ => return self.open_strict(span),
            },
            _ => return self.fail(Code::InvalidArguments, span, "`zip` takes no keyword but `strict`"),
        })
    }

    pub(super) fn side_by_side(&mut self, call: &ast::Call, span: Span) -> Checked<Source> {
        let is_strict = self.is_strict(call, span)?;
        if let [only] = call.args.as_slice()
            && let Ast::Star(rows) = self.exprs[*only].kind
        {
            return self.turned_rows(rows, is_strict, span);
        }
        let (mut before, mut gives) = (Vec::new(), Vec::new());
        let (mut test, mut after) = (None, Vec::new());
        for (at, id) in (0..).zip(&call.args) {
            self.no_rows_beside(*id)?;
            let one = self.unsifted(*id)?;
            after.splice(0..0, one.after);
            before.extend(one.before);
            gives.push(one.gives);
            test = Some(match test {
                Some(earlier) if is_strict => self.both_or_neither(earlier, one.test, at, span)?,
                Some(earlier) => self.add(ExprKind::And(earlier, one.test), Type::Bool, span),
                None => one.test,
            });
        }
        match test {
            Some(test) => {
                let mut source = Source::new(before, test, Gives::Many(gives));
                source.after = after;
                Ok(source)
            }
            None => self.fail(Code::InvalidArguments, span, "`zip` takes at least one argument"),
        }
    }

    fn both_or_neither(&mut self, first: ExprId, then: ExprId, at: i64, span: Span) -> Checked<ExprId> {
        let mut other = [first; 2];
        for (is_longer, side) in [false, true].into_iter().zip(&mut other) {
            let is_longer = self.add(ExprKind::Literal(Literal::Bool(is_longer)), Type::Bool, span);
            let at = self.literal_int(at, span);
            *side = self.library(functions::FAIL_UNEVEN, vec![at, is_longer], span)?;
        }
        let [shorter, longer] = other;
        let [yes, no] =
            [true, false].map(|b| self.add(ExprKind::Literal(Literal::Bool(b)), Type::Bool, span));
        let both = self.add(ExprKind::Choice(then, yes, shorter), Type::Bool, span);
        let neither = self.add(ExprKind::Choice(then, longer, no), Type::Bool, span);
        Ok(self.add(ExprKind::Choice(first, both, neither), Type::Bool, span))
    }

    pub(crate) fn entries(&mut self, made: ExprId, name: &str, span: Span) -> Checked<Source> {
        let (mut source, read, at) = self.spots(made, span)?;
        source.gives = self.entry(read, name, at, span)?;
        Ok(source)
    }

    pub(crate) fn entry(&mut self, read: ExprId, name: &str, at: ExprId, span: Span) -> Checked<Gives> {
        let key = self.asked(read, methods::AT_SPOT, at, span)?;
        let value = self.asked(read, methods::VALUE_AT, at, span)?;
        Ok(match name {
            "keys" => Gives::One(key),
            "values" => Gives::One(value),
            _ => Gives::Many(vec![Gives::One(key), Gives::One(value)]),
        })
    }

    pub(crate) fn is_spot(&mut self, at: ExprId, span: Span) -> ExprId {
        let zero = self.literal_int(0, span);
        self.add(ExprKind::Compare(Compare::MoreEq, at, zero), Type::Bool, span)
    }

    pub(crate) fn asked(&mut self, of: ExprId, name: &str, at: ExprId, span: Span) -> Checked<ExprId> {
        let func = self.method_of(of, name).ok_or(Failed)?;
        self.send(func, of, vec![at], span)
    }

    fn spots(&mut self, made: ExprId, span: Span) -> Checked<(Source, ExprId, ExprId)> {
        match self.method_of(made, methods::SPOTS) {
            Some(count) => self.stepping(made, span, |cx, read, at| {
                let one = cx.literal_int(1, span);
                let next = cx.library(functions::RAW_WRAP_ADD, vec![at, one], span)?;
                let count = cx.send(count, read, Vec::new(), span)?;
                Ok((next, cx.add(ExprKind::Compare(Compare::Less, at, count), Type::Bool, span)))
            }),
            None => {
                let next = self.method_of(made, methods::NEXT_SPOT).ok_or(Failed)?;
                self.spots_by(made, next, span)
            }
        }
    }

    fn spots_by(&mut self, made: ExprId, next: FuncId, span: Span) -> Checked<(Source, ExprId, ExprId)> {
        let same = self.method_of(made, methods::SAME_SIZE).filter(|_| self.yields.is_some());
        let Some(same) = same.filter(|_| self.scope.in_program()) else {
            return self.stepping(made, span, |cx, read, at| {
                Ok((cx.send(next, read, vec![at], span)?, cx.is_spot(at, span)))
            });
        };
        let mut before = Vec::new();
        let (mut source, read, at) = self.stepping(made, span, |cx, read, at| {
            let long = cx.method_of(read, "__len__").ok_or(Failed)?;
            let long = cx.send(long, read, Vec::new(), span)?;
            let (size, size_read) = cx.kept(long);
            before.push(StmtKind::Set(size, long));
            let check = cx.send(same, read, vec![size_read], span)?;
            let next = cx.send(next, read, vec![at], span)?;
            let next = cx.blocked(vec![StmtKind::Expr(check)], next, span);
            Ok((next, cx.is_spot(at, span)))
        })?;
        source.before.extend(before);
        Ok((source, read, at))
    }

    fn stepping(
        &mut self,
        made: ExprId,
        span: Span,
        step: impl FnOnce(&mut Self, ExprId, ExprId) -> Checked<(ExprId, ExprId)>,
    ) -> Checked<(Source, ExprId, ExprId)> {
        let (local, read) = self.lent(made);
        let start = self.starts(local, made);
        let (at, first, at_read) = self.places(span);
        let (next, test) = step(self, read, at_read)?;
        let test = self.add(ExprKind::Set(at, next, test), Type::Bool, span);
        Ok((Source::new(vec![start, first], test, Gives::Many(Vec::new())), read, at_read))
    }

    pub(crate) fn object_source(&mut self, made: ExprId, span: Span) -> Checked<Source> {
        let of = self.of(made);
        if self.scope.in_program() && self.world.waited_items(&of).is_some() {
            let fix = Fix::help("write `async for` in an `async def`");
            let text = "an async generator is looped over with `async for`";
            return self.fail_with(Code::InvalidLoop, span, text, fix);
        }
        if of == Type::Str {
            let (next, item) =
                (self.world.library(functions::STR_NEXT_SPOT)?, self.world.library(functions::STR_AT_SPOT)?);
            let (mut source, read, at) = self.spots_by(made, next, span)?;
            source.gives = Gives::One(self.send(item, read, vec![at], span)?);
            return Ok(source);
        }
        if let Some(all) = self.world.sides_of(&of) {
            let list = self.tuple_listed(made, &all, span)?;
            return self.object_source(list, span);
        }
        if let Some(keys) = self.key_told(made, functions::KEY_LIST, span)? {
            return self.object_source(keys, span);
        }
        if self.method_of(made, methods::NEXT_SPOT).is_some() {
            let (mut source, read, at) = self.spots(made, span)?;
            let item = self.asked(read, methods::AT_SPOT, at, span)?;
            if self.of(item).is_unknown() {
                return Err(Failed);
            }
            source.gives = Gives::One(item);
            return Ok(source);
        }
        if self.world.classes.is_iterator(&of) {
            return self.iterator_source(made, span);
        }
        if let Some(source) = self.own_iterator(made, span)? {
            return Ok(source);
        }
        self.union_source(made, &of, span)
    }

    fn union_source(&mut self, made: ExprId, of: &Type, span: Span) -> Checked<Source> {
        if let Type::Union(all) = of
            && let Some(item) = self.item_of_tuples(all, span)
        {
            let decl = self.world.library_class(classes::TUPLE).ok_or(Failed)?;
            let many = self.world.class_type(decl, vec![item]);
            let made = self.fitted(made, &many).ok_or(Failed)?;
            return self.object_source(made, span);
        }
        if of.members().contains(&Type::None) && *of != Type::None {
            return self.may_be_none("loop over it", made, span);
        }
        let text = format!("cannot loop over {of}");
        let is_shown = self.exprs.iter().any(|expr| match &expr.kind {
            Ast::List(_) | Ast::Set(_) | Ast::Dict(_) | Ast::Tuple(_) => expr.span == span,
            _ => false,
        });
        if *of != Type::Int || !span.in_program() || is_shown {
            return self.fail(Code::InvalidLoop, span, text);
        }
        let told = format!("range({})", self.world.input.sources.text(span));
        let help = format!("count up to it with `{told}`");
        self.fail_with(Code::InvalidLoop, span, text, Fix::unsafe_one(help, vec![Edit { span, text: told }]))
    }

    pub(crate) fn joined_up(&mut self, gives: Gives, span: Span) -> ExprId {
        match gives {
            Gives::One(value) => value,
            Gives::Many(all) => {
                let mut parts: Vec<ExprId> = all.into_iter().map(|one| self.joined_up(one, span)).collect();
                for part in &mut parts {
                    if self.is_lent_place(*part) {
                        *part = self.lend(*part);
                    }
                }
                self.tuple_made(parts, span)
            }
        }
    }

    pub(crate) fn take(
        &mut self,
        target: ast::ExprId,
        gives: Gives,
        from: ast::ExprId,
    ) -> Checked<Vec<StmtKind>> {
        let span = self.exprs[target].span;
        match (&self.exprs[target].kind, gives) {
            (Ast::Tuple(targets) | Ast::List(targets), Gives::Many(all)) if targets.len() == all.len() => {
                let mut out = Vec::new();
                for (one, gives) in targets.clone().into_iter().zip(all) {
                    out.extend(self.take(one, gives, from)?);
                }
                Ok(out)
            }
            (_, gives) => {
                let made = self.joined_up(gives, span);
                self.takes_pairs(target, made, from)?;
                self.set_made(target, made, from)
            }
        }
    }
}
