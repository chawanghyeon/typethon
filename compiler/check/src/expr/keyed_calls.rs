use types::syntax::diagnostics::{Code, Fix, Span};
use types::syntax::{self as ast, Binary, Compare, ExprKind as Ast, Literal, Many, Name};
use types::{ExprId, ExprKind, StmtKind, Type};

use crate::context::FnCx;
use crate::stmt::narrow::Sides;
use crate::stmt::stores::Given;
use crate::stmt::tests::Tested;
use crate::{Checked, Failed};
use declare::class::data::word;
use declare::class::keyed::Keyed;
use declare::name::names::{classes, functions, methods};

type Pairs = Vec<(ast::ExprId, usize, ast::ExprId)>;

impl FnCx<'_, '_> {
    pub(super) fn wanted_keys(&self, wanted: Option<&Type>) -> Option<Keyed> {
        wanted?.members().iter().find_map(|one| self.world.keyed(one))
    }

    pub(crate) fn key_wanted(&mut self, of: ast::ExprId, key: ast::ExprId) -> Option<Type> {
        if self.runs(of) {
            return None;
        }
        let made = self.expr(of).ok()?;
        let kind = self.of(made);
        if self.world.is_any(&kind) {
            return Some(kind);
        }
        if let Some(item) = self.world.args_as(&kind, classes::DICT).and_then(|args| args.last()) {
            return Some(item.clone()).filter(|item| self.world.is_any(item));
        }
        let keyed = self.world.keyed(&kind)?;
        keyed.at(&self.literal_text(key)?).map(|at| keyed.known(at))
    }

    fn pairs_in(&mut self, keyed: &Keyed, rows: &[(Option<ast::ExprId>, ast::ExprId)]) -> Checked<Pairs> {
        let mut found = Pairs::new();
        for (key, value) in rows {
            let Some(key) = key else {
                return self.unsupported("`**` in a display with fixed keys", self.exprs[*value].span);
            };
            found.push((*key, self.key_named(keyed, *key, self.exprs[*key].span)?, *value));
        }
        Ok(found)
    }

    fn key_value(
        &mut self,
        keyed: &Keyed,
        (at, value): (usize, ast::ExprId),
        number: usize,
    ) -> Checked<ExprId> {
        let known = keyed.known(at);
        let made = self.expected(value, Some(&known))?;
        if let Some(made) = self.fitted(made, &known) {
            return self.fitted(made, &keyed.fields[at].kind).ok_or(Failed);
        }
        let text = format!("argument {number} of `{}` must be {known}, got {}", keyed.name, self.of(made));
        self.fail(Code::InvalidArgumentType, self.exprs[value].span, text)
    }

    pub(super) fn made_with_keys(
        &mut self,
        keyed: &Keyed,
        rows: &[(Option<ast::ExprId>, ast::ExprId)],
        span: Span,
    ) -> Checked<ExprId> {
        let pairs = self.pairs_in(keyed, rows)?;
        let given = pairs.iter().map(|(_, at, value)| (*at, *value)).collect();
        self.made_by_place(keyed, given, span)
    }

    pub(crate) fn made_by_words(&mut self, keyed: &Keyed, call: &ast::Call, span: Span) -> Checked<ExprId> {
        if let ([only], []) = (call.args.as_slice(), call.keywords.as_slice()) {
            let own = self.world.own_type(keyed.class);
            let made = self.expected(*only, Some(&own))?;
            return if self.is_new(made) { Ok(made) } else { self.keys_copied(made, keyed, span) };
        }
        let mut given = Vec::new();
        for word in &call.keywords {
            let shown = word.name.as_deref().unwrap_or("**");
            let Some(at) = keyed.at(shown).filter(|_| call.args.is_empty()) else {
                let text = format!("`{}` has no key `{shown}`", keyed.name);
                return self.fail(Code::InvalidArguments, self.exprs[word.value].span, text);
            };
            given.push((at, word.value));
        }
        self.made_by_place(keyed, given, span)
    }

    fn made_by_place(
        &mut self,
        keyed: &Keyed,
        given: Vec<(usize, ast::ExprId)>,
        span: Span,
    ) -> Checked<ExprId> {
        let is_plain = given.windows(2).all(|two| two[0].0 < two[1].0);
        let (mut out, mut order) = (Vec::new(), String::new());
        let mut parts: Vec<Option<ExprId>> = vec![None; keyed.fields.len()];
        for (number, one) in given.into_iter().enumerate() {
            let value = self.key_value(keyed, one, number + 1)?;
            if parts[one.0].is_none() {
                order += &keyed.fields[one.0].name;
                order.push(';');
            }
            parts[one.0] = Some(if is_plain {
                value
            } else {
                let (local, read) = self.kept(value);
                out.push(StmtKind::Set(local, value));
                read
            });
        }
        parts[0] = Some(self.text_literal(&order, span));
        let mut made = Vec::new();
        for (at, part) in parts.into_iter().enumerate() {
            made.push(match part {
                Some(part) => part,
                None if keyed.may_lack[at] => {
                    let none = self.literal(&Literal::None, span)?;
                    self.fitted(none, &keyed.fields[at].kind).ok_or(Failed)?
                }
                None => {
                    let name = &keyed.fields[at].name;
                    let text = format!("`{}` needs the key `{name}`", keyed.name);
                    let fix = Fix::help(format!("add `\"{name}\": ...` to the display"));
                    return self.fail_with(Code::InvalidArguments, span, text, fix);
                }
            });
        }
        let made = self.add(ExprKind::Make(made), self.world.own_type(keyed.class), span);
        Ok(if out.is_empty() { made } else { self.blocked(out, made, span) })
    }

    pub(crate) fn key_set(
        &mut self,
        made: ExprId,
        (target, key): (ast::ExprId, ast::ExprId),
        given: &Given,
    ) -> Checked<Option<Vec<StmtKind>>> {
        let Some(keyed) = self.world.keyed(&self.of(made)) else {
            return Ok(None);
        };
        self.changeable(made)?;
        let at = self.key_named(&keyed, key, self.exprs[key].span)?;
        let known = keyed.known(at);
        let shown = self.world.text(self.scope.unit, target).into();
        let value = self.fits(&shown, &known, given)?;
        let value = self.fitted(value, &keyed.fields[at].kind).ok_or(Failed)?;
        let mut out = Vec::new();
        let value = if self.spot(made).is_none() && self.runs(given.written) {
            self.made_first(value, &mut out)
        } else {
            value
        };
        let read = self.key_kept(made, &mut out);
        out.extend(self.key_put((read, at), value, &keyed, self.exprs[target].span)?);
        Ok(Some(out))
    }

    pub(crate) fn key_changed(
        &mut self,
        (made, key): (ExprId, ast::ExprId),
        (op, by): (Binary, ast::ExprId),
        span: Span,
    ) -> Checked<Option<Vec<StmtKind>>> {
        let Some(keyed) = self.world.keyed(&self.of(made)) else {
            return Ok(None);
        };
        let mut out = Vec::new();
        self.changeable(made)?;
        let read = self.key_kept(made, &mut out);
        let item = self.key_read(read, key, span)?.ok_or(Failed)?;
        let at = self.key_named(&keyed, key, span)?;
        let of = self.of(item);
        let Some(value) = self.changed_by(op, (item, by), &mut out, span)? else {
            return Ok(Some(out));
        };
        let Some(value) = self.fitted(value, &keyed.fields[at].kind) else {
            let text = format!("this would change the type from {of} to {}", self.of(value));
            return self.fail(Code::InvalidAssignment, span, text);
        };
        out.extend(self.key_put((read, at), value, &keyed, span)?);
        Ok(Some(out))
    }

    pub(crate) fn key_tested(
        &mut self,
        left: ast::ExprId,
        rest: &[(Compare, ast::ExprId)],
        span: Span,
    ) -> Checked<Option<Tested>> {
        let [(op @ (Compare::In | Compare::NotIn), home)] = rest else {
            return Ok(None);
        };
        let Some(key) = self.literal_text(left) else {
            return Ok(None);
        };
        if self.view(*home).is_some() {
            return Ok(None);
        }
        let (errors, narrowed) = (self.world.errors.len(), self.narrowed.clone());
        let made = self.expr(*home);
        let keyed = made.as_ref().ok().and_then(|made| self.world.keyed(&self.of(*made)));
        let (Ok(made), Some(keyed)) = (made, keyed) else {
            self.world.errors.truncate(errors);
            self.narrowed = narrowed;
            return Ok(None);
        };
        let is_in = *op == Compare::In;
        let Some(at) = keyed.at(&key).filter(|at| keyed.may_lack[*at]) else {
            let answer = self.truth_of(keyed.at(&key).is_some() == is_in, span);
            return Ok(Some((self.after_made(made, answer, span), Sides::default())));
        };
        let place = self.key_place(made, &keyed, at, span);
        let lacks = self.is_member(place, vec![Type::None], span);
        let known = self.tested_spot(place).map_or_else(Sides::default, |spot| {
            (vec![(spot.clone(), keyed.known(at))], vec![(spot, Type::None)])
        });
        Ok(Some(if is_in { (self.not(lacks, span), known) } else { (lacks, (known.1, known.0)) }))
    }

    fn key_or(
        &mut self,
        (test, there): (ExprId, ExprId),
        other: ast::ExprId,
        out: &mut Vec<StmtKind>,
        span: Span,
    ) -> Checked<ExprId> {
        let of = self.of(there);
        let mut other_made = self.expected(other, Some(&of))?;
        if self.runs(other) {
            other_made = self.made_first(other_made, out);
        }
        let joined = self.one_type(&of, &self.of(other_made), span)?;
        let joined = self.joined_sides([there, other_made], joined);
        let there = self.fitted(there, &joined).ok_or(Failed)?;
        let other = self.fitted(other_made, &joined).ok_or(Failed)?;
        Ok(self.add(ExprKind::Choice(test, there, other), joined, span))
    }

    fn key_got(&mut self, made: ExprId, keyed: &Keyed, args: &[ast::ExprId], span: Span) -> Checked<ExprId> {
        let (key, other) = match args {
            [key] => (*key, None),
            [key, other] => (*key, Some(*other)),
            _ => return self.miscounted("get", args.len(), span),
        };
        let at = self.key_named(keyed, key, span)?;
        let place = self.key_place(made, keyed, at, span);
        let read = self.read(place);
        let Some(other) = other else {
            return Ok(self.counted_part(read));
        };
        if keyed.may_lack[at] && self.of(read) == Type::None {
            return self.expected(other, Some(&keyed.known(at)));
        }
        let there = self.seen_as(read, keyed.known(at));
        let there = self.counted_part(there);
        let mut out = Vec::new();
        let test = if keyed.may_lack[at] {
            let lacks = self.is_member(place, vec![Type::None], span);
            self.not(lacks, span)
        } else {
            self.truth_of(true, span)
        };
        let found = self.key_or((test, there), other, &mut out, span)?;
        Ok(if out.is_empty() { found } else { self.blocked(out, found, span) })
    }

    fn key_popped(
        &mut self,
        made: ExprId,
        keyed: &Keyed,
        args: &[ast::ExprId],
        span: Span,
    ) -> Checked<ExprId> {
        let (key, other) = match args {
            [key] => (*key, None),
            [key, other] => (*key, Some(*other)),
            _ => return self.miscounted("pop", args.len(), span),
        };
        let at = self.key_named(keyed, key, span)?;
        let mut out = Vec::new();
        let read = self.key_kept(made, &mut out);
        let (old, more) = self.key_removed((read, at), keyed, span)?;
        out.extend(more);
        let lacks = self.is_member(old, vec![Type::None], span);
        let there = self.seen_as(old, keyed.known(at));
        let found = if let Some(other) = other {
            let test = self.not(lacks, span);
            self.key_or((test, there), other, &mut out, span)?
        } else {
            let name = self.text_literal(&keyed.fields[at].name, span);
            let fails = StmtKind::Expr(self.library(functions::KEY_MISSING, vec![name], span)?);
            out.push(StmtKind::If(lacks, vec![types::Stmt { kind: fails, span }], Vec::new()));
            there
        };
        Ok(self.blocked(out, found, span))
    }

    pub(crate) fn key_deleted(
        &mut self,
        made: ExprId,
        key: ast::ExprId,
        span: Span,
    ) -> Checked<Option<StmtKind>> {
        let Some(keyed) = self.world.keyed(&self.of(made)) else {
            return Ok(None);
        };
        self.key_popped(made, &keyed, &[key], span).map(|made| Some(StmtKind::Expr(made)))
    }

    fn keys_copied(&mut self, made: ExprId, keyed: &Keyed, span: Span) -> Checked<ExprId> {
        self.all_shared(keyed, "a second one of it", span)?;
        let mut out = Vec::new();
        let read = self.key_kept(made, &mut out);
        let mut parts = Vec::new();
        for at in 0..keyed.fields.len() {
            let part = self.key_place(read, keyed, at, span);
            let of = self.of(part);
            parts.push(self.add(ExprKind::Copy(part), of, span));
        }
        let made = self.add(ExprKind::Make(parts), self.world.own_type(keyed.class), span);
        Ok(self.blocked(out, made, span))
    }

    fn all_shared(&mut self, keyed: &Keyed, what: &str, span: Span) -> Checked<()> {
        let held = keyed.fields.iter().find(|field| !self.world.classes.is_shared(&field.kind));
        let Some(field) = held else {
            return Ok(());
        };
        let text = format!(
            "`{what}` would put the {} of `{}` in two places, which CPython lets both change",
            field.kind.without(|one| *one == Type::None),
            field.name
        );
        let fix = Fix::help("build the new value with a copy of each part that changes");
        self.fail_with(Code::SharedReference, span, text, fix)
    }

    fn keys_updated(
        &mut self,
        made: ExprId,
        keyed: &Keyed,
        call: &ast::Call,
        span: Span,
    ) -> Checked<Vec<StmtKind>> {
        self.changeable(made)?;
        let mut out = Vec::new();
        let read = self.key_kept(made, &mut out);
        let mut given = match call.args.as_slice() {
            [] => Vec::new(),
            [only] => match &self.exprs[*only].kind {
                Ast::Dict(rows) => {
                    self.pairs_in(keyed, rows)?.into_iter().map(|(_, at, value)| (at, value)).collect()
                }
                _ => return self.keys_poured((read, *only), keyed, out, span),
            },
            all => return self.miscounted("update", all.len(), span),
        };
        for word in &call.keywords {
            let shown = word.name.as_deref().unwrap_or("**");
            let Some(at) = keyed.at(shown) else {
                let text = format!("`{}` has no key `{shown}`", keyed.name);
                return self.fail(Code::InvalidIndex, self.exprs[word.value].span, text);
            };
            given.push((at, word.value));
        }
        let mut puts = Vec::new();
        for (number, one) in given.into_iter().enumerate() {
            let value = self.key_value(keyed, one, number + 1)?;
            puts.push((one.0, self.made_first(value, &mut out)));
        }
        for (at, value) in puts {
            out.extend(self.key_put((read, at), value, keyed, span)?);
        }
        Ok(out)
    }

    fn keys_poured(
        &mut self,
        (read, from): (ExprId, ast::ExprId),
        keyed: &Keyed,
        mut out: Vec<StmtKind>,
        span: Span,
    ) -> Checked<Vec<StmtKind>> {
        let own = self.world.own_type(keyed.class);
        let other = self.expected(from, Some(&own))?;
        let Some(others) = self.world.keyed(&self.of(other)) else {
            let text =
                format!("`update` of `{}` takes a value with its keys, got {}", keyed.name, self.of(other));
            return self.fail(Code::InvalidArgumentType, self.exprs[from].span, text);
        };
        self.all_shared(&others, "update", span)?;
        let other = self.key_kept(other, &mut out);
        let order = self.key_place(other, &others, 0, span);
        out.extend(self.each_key(order, &others, span, |cx, at| {
            let name = &others.fields[at].name;
            let Some(into) = keyed.at(name) else {
                let text = format!("`{}` has no key `{name}`.", keyed.name);
                return cx.fail(Code::InvalidIndex, span, text);
            };
            let part = cx.key_copy((other, at), &others, span);
            let place = cx.key_place(read, keyed, into, span);
            cx.changed(place);
            let value = cx.fitted(part, &keyed.fields[into].kind).ok_or(Failed)?;
            let put = cx.key_put((read, into), value, keyed, span)?;
            cx.changed(place);
            Ok(put)
        })?);
        Ok(out)
    }

    pub(crate) fn key_entries(&mut self, made: ExprId, name: &str, span: Span) -> Checked<Option<ExprId>> {
        let Some(keyed) = self.world.keyed(&self.of(made)) else {
            return Ok(None);
        };
        if name == "keys" {
            return self.key_told(made, functions::KEY_LIST, span);
        }
        self.all_shared(&keyed, &format!("{name}()"), span)?;
        let held = Type::union((1..keyed.fields.len()).map(|at| keyed.known(at)).collect::<Vec<_>>());
        let of = if name == "values" { held.clone() } else { Type::Tuple([Type::Str, held.clone()].into()) };
        let mut out = Vec::new();
        let read = self.key_kept(made, &mut out);
        let list = self.filled(Many::List, Vec::new(), vec![of], span)?;
        let (local, listed) = self.kept(list);
        out.push(StmtKind::Set(local, list));
        let order = self.key_place(read, &keyed, 0, span);
        out.extend(self.each_key(order, &keyed, span, |cx, at| {
            let part = cx.key_copy((read, at), &keyed, span);
            let value = cx.fitted(part, &held).ok_or(Failed)?;
            let item = if name == "values" {
                value
            } else {
                let key = cx.text_literal(&keyed.fields[at].name, span);
                cx.tuple_made(vec![key, value], span)
            };
            cx.part_of(listed, methods::APPEND, vec![item], span).map(|made| vec![StmtKind::Expr(made)])
        })?);
        Ok(Some(self.blocked(out, listed, span)))
    }

    pub(crate) fn key_sent(
        &mut self,
        made: ExprId,
        name: &Name,
        call: &ast::Call,
        span: Span,
    ) -> Checked<Option<ExprId>> {
        let Some(keyed) = self.world.keyed(&self.of(made)) else {
            return Ok(None);
        };
        if word(call, "default").is_some() {
            return self.unsupported("this keyword", span);
        }
        if self.world.copies_keys(name) {
            return self.keys_copied(made, &keyed, span).map(Some);
        }
        match &**name {
            "get" => self.key_got(made, &keyed, &call.args, span).map(Some),
            "pop" => self.key_popped(made, &keyed, &call.args, span).map(Some),
            "keys" | "values" | "items" => self.key_entries(made, name, span),
            "update" => {
                let out = self.keys_updated(made, &keyed, call, span)?;
                let none = self.literal(&Literal::None, span)?;
                Ok(Some(self.blocked(out, none, span)))
            }
            "setdefault" => {
                let text = format!(
                    "`setdefault` adds a key that its own type may not have, so `{}` has none",
                    keyed.name
                );
                let fix = Fix::help("set or remove each key by name");
                self.fail_with(Code::UnresolvedAttribute, span, text, fix)
            }
            _ => Ok(None),
        }
    }
}
