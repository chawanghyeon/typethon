use std::iter::Peekable;
use std::str::Chars;
use types::syntax::diagnostics::{Code, Fix, Span};
use types::syntax::{self as ast, ExprKind as Ast, Shown};
use types::{ExprId, ExprKind, Type};

use crate::Checked;
use crate::context::FnCx;
use crate::expr::templates::{Filling, Kept, Part};
use declare::name::names::functions;

const UNREAD: &str = "not all arguments converted during string formatting";

enum Size {
    None,
    Star,
    Told(String),
}

struct Mark {
    key: Option<String>,
    flags: String,
    wide: Size,
    exact: Size,
    kind: char,
}

enum Given {
    Row(Vec<ExprId>),
    Table(ExprId),
    Words(Vec<(String, ExprId)>),
}

struct Values {
    given: Given,
    next: usize,
    span: Span,
}

fn size(rest: &mut Peekable<Chars>) -> Size {
    if rest.next_if_eq(&'*').is_some() {
        return Size::Star;
    }
    let mut digits = String::new();
    while let Some(digit) = rest.next_if(char::is_ascii_digit) {
        digits.push(digit);
    }
    if digits.is_empty() { Size::None } else { Size::Told(digits) }
}

fn mark(rest: &mut Peekable<Chars>, long: usize) -> Result<Mark, String> {
    let key = key(rest)?;
    let mut flags = String::new();
    while let Some(flag) = rest.next_if(|one| "-+ #0".contains(*one)) {
        flags.push(flag);
    }
    let wide = size(rest);
    let exact = match rest.next_if_eq(&'.').map(|_| size(rest)) {
        Some(Size::None) => Size::Told("0".into()),
        Some(told) => told,
        None => Size::None,
    };
    rest.next_if(|one| "hlL".contains(*one));
    let at = long - rest.clone().count();
    let kind = rest.next().ok_or("incomplete format")?;
    if !"diouxXeEfFgGcrsa".contains(kind) {
        let shown = if kind.is_ascii() { kind } else { '?' };
        let code = u32::from(kind);
        return Err(format!("unsupported format character '{shown}' ({code:#x}) at index {at}"));
    }
    let kind = if matches!(kind, 'i' | 'u') { 'd' } else { kind };
    Ok(Mark { key, flags, wide, exact, kind })
}

fn key(rest: &mut Peekable<Chars>) -> Result<Option<String>, String> {
    if rest.next_if_eq(&'(').is_none() {
        return Ok(None);
    }
    let (mut name, mut open) = (String::new(), 1);
    for letter in rest.by_ref() {
        open += i32::from(letter == '(') - i32::from(letter == ')');
        if open == 0 {
            return Ok(Some(name));
        }
        name.push(letter);
    }
    Err("incomplete format key".to_owned())
}

fn shown_as(kind: char) -> Shown {
    match kind {
        'r' => Shown::Repr,
        'a' => Shown::Ascii,
        's' => Shown::Str,
        _ => Shown::Plain,
    }
}

fn wrong(kind: char, of: &Type) -> String {
    match kind {
        'o' | 'x' | 'X' if *of == Type::Float => {
            format!("Unknown format code '{kind}' for object of type 'float'")
        }
        'o' | 'x' | 'X' => format!("%{kind} format: an integer is required, not {of}"),
        'd' => format!("%d format: a real number is required, not {of}"),
        'c' => "%c requires int or char".to_owned(),
        _ => format!("must be real number, not {of}"),
    }
}

impl FnCx<'_, '_> {
    pub(super) fn percent(&mut self, text: &str, values: ast::ExprId, span: Span) -> Checked<ExprId> {
        let (kept, whole) = self.percented(text, &Filling::of(self.exprs, values), span)?;
        Ok(self.after_all(kept, whole, span))
    }

    fn percent_given(&mut self, filling: &Filling, kept: &mut Kept, span: Span) -> Checked<Given> {
        let values = match filling {
            Filling::Row(all) => return self.all(all, |cx, id| cx.put_by(id, kept)).map(Given::Row),
            Filling::One(values) => *values,
        };
        Ok(match &self.exprs[values].kind {
            Ast::Dict(all) => {
                let mut words = Vec::new();
                for (key, value) in all {
                    let Some(key) = key.and_then(|key| self.literal_text(key)) else {
                        let text =
                            "`%(name)s` reads a dict held in a variable, or one written out with text keys";
                        return self.wrong_format(text, span);
                    };
                    words.push((key, self.put_by(*value, kept)?));
                }
                Given::Words(words)
            }
            _ => {
                let read = self.put_by(values, kept)?;
                let of = self.of(read);
                if self.world.sides_of(&of).is_some() || self.world.many_of(&of).is_some() {
                    let text = "`%` formats the items of a tuple, not the tuple";
                    let fix = Fix::help(
                        "pass one value per field, as `% (a, b)`, or `% (pair,)` to show the tuple",
                    );
                    return self.fail_with(Code::InvalidFormat, self.exprs[values].span, text, fix);
                }
                let is_table = ["list", "dict"].iter().any(|name| !self.held_by(Some(&of), name).is_empty());
                if is_table { Given::Table(read) } else { Given::Row(vec![read]) }
            }
        })
    }

    pub(crate) fn percented(&mut self, text: &str, filling: &Filling, span: Span) -> Checked<(Kept, ExprId)> {
        let mut kept = Kept::new();
        let given = self.percent_given(filling, &mut kept, span)?;
        let mut values = Values { given, next: 0, span };
        let parts = self.percent_parts(text, &mut values)?;
        if matches!(&values.given, Given::Row(all) if values.next < all.len()) {
            return self.wrong_format(UNREAD, span);
        }
        Ok((kept, self.composed_text(parts, span)?))
    }

    fn percent_parts(&mut self, text: &str, values: &mut Values) -> Checked<Vec<Part>> {
        let (mut parts, mut plain, mut rest) = (Vec::new(), String::new(), text.chars().peekable());
        let long = text.chars().count();
        while let Some(letter) = rest.next() {
            if letter != '%' {
                plain.push(letter);
                continue;
            }
            if rest.next_if_eq(&'%').is_some() {
                plain.push('%');
                continue;
            }
            let mark = match mark(&mut rest, long) {
                Ok(mark) => mark,
                Err(text) => return self.wrong_format(&text, values.span),
            };
            parts.push(Part::Text(std::mem::take(&mut plain)));
            parts.push(self.percent_mark(&mark, values)?);
        }
        parts.push(Part::Text(plain));
        Ok(parts)
    }

    fn percent_next(&mut self, key: Option<&str>, values: &mut Values) -> Checked<ExprId> {
        let span = values.span;
        match (&values.given, key) {
            (Given::Row(all), None) => {
                let found = all.get(values.next).copied();
                values.next += 1;
                match found {
                    Some(value) => Ok(value),
                    None => self.wrong_format("not enough arguments for format string", span),
                }
            }
            (Given::Table(table), None) if values.next == 0 => {
                values.next = 1;
                Ok(*table)
            }
            (Given::Table(table), Some(key)) => {
                let table = *table;
                values.next = 1;
                let key = self.text_literal(key, span);
                self.item_at(table, key, span)
            }
            (Given::Words(words), Some(key)) => match words.iter().find(|(word, _)| word == key) {
                Some((_, value)) => Ok(*value),
                None => {
                    let text = format!("the template reads `{key}`, which the dict does not hold");
                    self.wrong_format(&text, span)
                }
            },
            (Given::Row(_), Some(_)) => self.wrong_format("format requires a mapping", span),
            _ => self.wrong_format("a template has `%(name)s` fields or plain ones, not both", span),
        }
    }

    fn percent_size(&mut self, size: &Size, values: &mut Values) -> Checked<ExprId> {
        let span = values.span;
        match size {
            Size::None => Ok(self.literal_int(-1, span)),
            Size::Told(digits) => match digits.parse() {
                Ok(n) => Ok(self.literal_int(n, span)),
                Err(_) => self.wrong_format("width too big", span),
            },
            Size::Star => {
                let value = self.percent_next(None, values)?;
                if self.of(value) == Type::Int {
                    return Ok(value);
                }
                self.wrong_format("* wants int", span)
            }
        }
    }

    fn percent_mark(&mut self, mark: &Mark, values: &mut Values) -> Checked<Part> {
        let span = values.span;
        if mark.key.is_some() && (matches!(mark.wide, Size::Star) || matches!(mark.exact, Size::Star)) {
            return self.wrong_format("a `%(name)s` field takes no `*`; write an f-string", span);
        }
        let wide = self.percent_size(&mark.wide, values)?;
        let exact = self.percent_size(&mark.exact, values)?;
        let value = self.percent_next(mark.key.as_deref(), values)?;
        let value = self.args_shown(value, span)?.unwrap_or(value);
        let shown = shown_as(mark.kind);
        if matches!((&mark.wide, &mark.exact), (Size::None, Size::None)) && shown != Shown::Plain {
            return Ok(Part::Value { value, shown, spec: Vec::new() });
        }
        let value = self.percent_value(value, mark.kind, span)?;
        let flags = self.text_literal(&mark.flags, span);
        let kind = if shown == Shown::Plain && mark.kind != 'c' { mark.kind } else { 's' };
        let kind = self.text_literal(&kind.to_string(), span);
        let star = |cx: &mut Self, size: &Size| {
            let is_star = ast::Literal::Bool(matches!(size, Size::Star));
            cx.add(ExprKind::Literal(is_star), Type::Bool, span)
        };
        let (wide_star, exact_star) = (star(self, &mark.wide), star(self, &mark.exact));
        let given = vec![flags, wide, wide_star, exact, exact_star, kind];
        let spec = self.library(functions::PERCENT_SPEC, given, span)?;
        Ok(Part::Value {
            value,
            shown,
            spec: vec![Part::Value { value: spec, shown: Shown::Str, spec: Vec::new() }],
        })
    }

    fn percent_value(&mut self, value: ExprId, kind: char, span: Span) -> Checked<ExprId> {
        let value = if "rsa".contains(kind) { value } else { self.plain(value)? };
        let of = self.of(value);
        match (kind, &of) {
            ('r' | 's' | 'a', _) | ('c', Type::Str) => Ok(value),
            ('d', Type::Float) => self.library(functions::FLOAT_TO_INT, vec![value], span),
            ('c', Type::Int) => self.library(functions::PERCENT_LETTER, vec![value], span),
            ('o' | 'x' | 'X', Type::Float) => self.wrong_format(&wrong(kind, &of), span),
            (_, Type::Int | Type::Bool | Type::Float) if kind != 'c' => Ok(value),
            _ => self.percent_object(value, kind, span),
        }
    }

    fn percent_object(&mut self, value: ExprId, kind: char, span: Span) -> Checked<ExprId> {
        let name = match kind {
            'd' => "int",
            'e' | 'E' | 'f' | 'F' | 'g' | 'G' => "float",
            _ => "",
        };
        match self.asked_object(name, value, span)? {
            Some(number) => Ok(number),
            None => self.wrong_format(&wrong(kind, &self.of(value)), span),
        }
    }
}
