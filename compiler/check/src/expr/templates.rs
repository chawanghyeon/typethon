use std::iter::Peekable;
use std::str::Chars;
use types::syntax::diagnostics::{Code, Fix, Span};
use types::syntax::{self as ast, ExprKind as Ast, Literal, Shown};
use types::{ExprId, LocalId, StmtKind, Type};

use crate::Checked;
use crate::context::FnCx;

pub(crate) enum Part {
    Text(String),
    Value { value: ExprId, shown: Shown, spec: Vec<Part> },
}

pub(crate) type Kept = Vec<(LocalId, ExprId)>;

pub(crate) enum Filling<'c> {
    Row(&'c [ast::ExprId]),
    One(ast::ExprId),
}

impl<'c> Filling<'c> {
    pub(crate) fn of(exprs: &'c ast::Exprs, id: ast::ExprId) -> Self {
        match &exprs[id].kind {
            Ast::Tuple(all) => Self::Row(all),
            _ => Self::One(id),
        }
    }
}

struct Given {
    values: Vec<ExprId>,
    words: Vec<(String, ExprId)>,
    table: Option<ExprId>,
    next: usize,
    is_counted: Option<bool>,
    span: Span,
}

fn field(rest: &mut Peekable<Chars>) -> Option<String> {
    let (mut inside, mut open) = (String::new(), 1);
    for letter in rest.by_ref() {
        match letter {
            '{' => open += 1,
            '}' => open -= 1,
            _ => {}
        }
        if open == 0 {
            return Some(inside);
        }
        inside.push(letter);
    }
    None
}

fn has_other_digits(text: &str) -> bool {
    text.split('{')
        .skip(1)
        .any(|field| field.chars().next().is_some_and(|first| !first.is_ascii() && first.is_numeric()))
}

fn head(name: &str) -> (&str, &str) {
    name.split_at(name.find(['.', '[']).unwrap_or(name.len()))
}

fn cut(inside: &str) -> (&str, Option<char>, &str) {
    let (name, spec) = inside.split_once(':').unwrap_or((inside, ""));
    match name.split_once('!') {
        Some((name, how)) => (name, how.chars().next(), spec),
        None => (name, None, spec),
    }
}

impl FnCx<'_, '_> {
    pub(crate) fn literal_text(&self, id: ast::ExprId) -> Option<String> {
        match &self.exprs[id].kind {
            Ast::Literal(Literal::Str(text)) => Some(text.to_string()),
            Ast::Name(name) => match self.told_literal(name) {
                Some(Literal::Str(text)) => Some(text.to_string()),
                _ => None,
            },
            _ => None,
        }
    }

    pub(crate) fn put_by(&mut self, id: ast::ExprId, kept: &mut Kept) -> Checked<ExprId> {
        let value = self.expr(id)?;
        if self.args_shown(value, self.exprs[id].span)?.is_some() {
            return Ok(value);
        }
        let (local, read) = self.lent(value);
        kept.push((local, value));
        Ok(read)
    }

    pub(crate) fn by_template(
        &mut self,
        of: ast::ExprId,
        name: &str,
        call: &ast::Call,
        span: Span,
    ) -> Checked<Option<ExprId>> {
        let Some(text) = self.literal_text(of) else {
            return Ok(None);
        };
        if has_other_digits(&text) {
            return Ok(None);
        }
        match (name, call.args.as_slice()) {
            ("format", _) => self.formatted(&text, call, span).map(Some),
            ("format_map", [table]) => self.formatted_by(&text, *table, span).map(Some),
            _ => Ok(None),
        }
    }

    pub(super) fn wrong_format<T>(&mut self, text: &str, span: Span) -> Checked<T> {
        self.fail(Code::InvalidFormat, span, text)
    }

    fn formatted(&mut self, text: &str, call: &ast::Call, span: Span) -> Checked<ExprId> {
        let mut kept = Kept::new();
        let values = self.all(&call.args, |cx, id| cx.put_by(id, &mut kept))?;
        let (mut words, mut table) = (Vec::new(), None);
        for word in &call.keywords {
            let value = self.put_by(word.value, &mut kept)?;
            match &word.name {
                Some(name) => words.push((name.to_string(), value)),
                None => table = Some(value),
            }
        }
        let mut given = Given { values, words, table, next: 0, is_counted: None, span };
        let parts = self.template(text, &mut given)?;
        self.composed(kept, parts, span)
    }

    fn formatted_by(&mut self, text: &str, table: ast::ExprId, span: Span) -> Checked<ExprId> {
        let value = self.expr(table)?;
        let (local, read) = self.lent(value);
        let mut given = Given {
            values: Vec::new(),
            words: Vec::new(),
            table: Some(read),
            next: 0,
            is_counted: None,
            span,
        };
        let parts = self.template(text, &mut given)?;
        self.composed(vec![(local, value)], parts, span)
    }

    fn template(&mut self, text: &str, given: &mut Given) -> Checked<Vec<Part>> {
        let (mut parts, mut plain, mut rest) = (Vec::new(), String::new(), text.chars().peekable());
        while let Some(letter) = rest.next() {
            match letter {
                '{' | '}' if rest.peek() == Some(&letter) => {
                    rest.next();
                    plain.push(letter);
                }
                '}' => return self.wrong_format("Single '}' encountered in format string", given.span),
                '{' if rest.peek().is_none() => {
                    return self.wrong_format("Single '{' encountered in format string", given.span);
                }
                '{' => {
                    let Some(inside) = field(&mut rest) else {
                        return self.wrong_format("expected '}' before end of string", given.span);
                    };
                    parts.push(Part::Text(std::mem::take(&mut plain)));
                    parts.push(self.template_field(&inside, given)?);
                }
                _ => plain.push(letter),
            }
        }
        parts.push(Part::Text(plain));
        Ok(parts)
    }

    fn template_field(&mut self, inside: &str, given: &mut Given) -> Checked<Part> {
        let (name, how, spec) = cut(inside);
        let shown = match how {
            None => Shown::Plain,
            Some('s') => Shown::Str,
            Some('r') => Shown::Repr,
            Some('a') => Shown::Ascii,
            Some(other) => {
                let text = format!("the `!{other}` conversion is not supported");
                return self.wrong_format(&text, given.span);
            }
        };
        let value = self.template_value(name, given)?;
        let spec = if spec.is_empty() { Vec::new() } else { self.template(spec, given)? };
        Ok(Part::Value { value, shown, spec })
    }

    fn template_value(&mut self, name: &str, given: &mut Given) -> Checked<ExprId> {
        let (first, path) = head(name);
        let span = given.span;
        let is_place = first.is_empty() || first.chars().all(char::is_numeric);
        let found = if is_place {
            self.template_place(first, given)?
        } else if let Some((_, value)) = given.words.iter().find(|(word, _)| word == first) {
            *value
        } else if let Some(table) = given.table {
            let key = self.text_literal(first, span);
            self.item_at(table, key, span)?
        } else {
            let text = format!("the template reads `{first}`, which `format` is not given");
            return self.wrong_format(&text, span);
        };
        self.template_path(found, path, span)
    }

    fn template_place(&mut self, first: &str, given: &mut Given) -> Checked<ExprId> {
        let is_counted = first.is_empty();
        if given.is_counted.is_some_and(|known| known != is_counted) {
            let text = "cannot switch from automatic field numbering to manual field specification";
            return self.wrong_format(text, given.span);
        }
        given.is_counted = Some(is_counted);
        let digits = first.chars().filter_map(|one| one.to_digit(10));
        let written = digits.fold(0_usize, |n, one| n.saturating_mul(10).saturating_add(one as usize));
        let at = if is_counted { given.next } else { written };
        given.next += usize::from(is_counted);
        match given.values.get(at) {
            Some(value) => Ok(*value),
            None => {
                let text = format!("Replacement index {at} out of range for positional args tuple");
                self.wrong_format(&text, given.span)
            }
        }
    }

    fn template_path(&mut self, mut value: ExprId, mut path: &str, span: Span) -> Checked<ExprId> {
        while !path.is_empty() {
            let (step, rest) = match path.strip_prefix('[').and_then(|rest| rest.split_once(']')) {
                Some((key, rest)) => {
                    let at = match key.parse::<i64>() {
                        Ok(at) => self.literal_int(at, span),
                        Err(_) => self.text_literal(key, span),
                    };
                    (self.item_at(value, at, span)?, rest)
                }
                None => {
                    let (name, rest) = head(path.trim_start_matches('.'));
                    if name.is_empty() {
                        let text = format!("`{path}` is not an attribute or an index CPython reads");
                        return self.wrong_format(&text, span);
                    }
                    (self.attribute_of(value, &name.into(), span)?, rest)
                }
            };
            (value, path) = (step, rest);
        }
        Ok(value)
    }

    pub(super) fn composed(&mut self, kept: Kept, parts: Vec<Part>, span: Span) -> Checked<ExprId> {
        let whole = self.composed_text(parts, span)?;
        Ok(self.after_all(kept, whole, span))
    }

    pub(super) fn composed_text(&mut self, parts: Vec<Part>, span: Span) -> Checked<ExprId> {
        let (_, maker, start) = self.maker(span)?;
        let mut body = vec![start];
        for part in parts {
            let put = match part {
                Part::Text(text) if text.is_empty() => continue,
                Part::Text(text) => {
                    let text = self.text_literal(&text, span);
                    self.puts(maker, text, span)?
                }
                Part::Value { value, shown, spec } if spec.is_empty() => {
                    self.put_value(value, shown, maker, span)?
                }
                Part::Value { value, shown, spec } => {
                    let spec = self.composed_text(spec, span)?;
                    self.specified((value, shown), spec, maker, span)?
                }
            };
            body.push(StmtKind::Expr(put));
        }
        self.made_text(maker, body, span)
    }

    pub(crate) fn format_call(&mut self, call: &ast::Call, span: Span) -> Checked<ExprId> {
        let made = self.all(&call.args, Self::expr)?;
        let (value, spec) = match made.as_slice() {
            [value] => (*value, None),
            [value, spec] => (*value, Some(*spec)),
            _ => return self.miscounted("format", made.len(), span),
        };
        let (local, read) = self.lent(value);
        let mut kept = vec![(local, value)];
        let spec = match spec {
            Some(spec) if self.of(spec) == Type::Str => {
                let (local, read) = self.lent(spec);
                kept.push((local, spec));
                read
            }
            Some(spec) => {
                let text = format!("the format spec must be str, got {}", self.of(spec));
                return self.fail_with(
                    Code::InvalidArgumentType,
                    span,
                    text,
                    Fix::help("write it as a text"),
                );
            }
            None => {
                let part = Part::Value { value: read, shown: Shown::Plain, spec: Vec::new() };
                return self.composed(kept, vec![part], span);
            }
        };
        let (_, maker, start) = self.maker(span)?;
        let put = self.specified((read, Shown::Plain), spec, maker, span)?;
        let whole = self.made_text(maker, vec![start, StmtKind::Expr(put)], span)?;
        Ok(self.after_all(kept, whole, span))
    }
}
