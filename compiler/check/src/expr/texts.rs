use types::syntax::diagnostics::Span;
use types::syntax::{self as ast, Literal, Piece, Shown};
use types::{ExprId, ExprKind, LocalId, Stmt, StmtKind, Type};

use crate::context::FnCx;
use crate::{Checked, Failed};
use declare::name::names::{Helper, classes, functions, methods};

fn room_of(pieces: &[Piece]) -> i64 {
    const LONGEST_NUMBER: usize = 32;
    let usual = |piece: &Piece| match piece {
        Piece::Text(text) => text.len(),
        Piece::Value { .. } => 8,
    };
    i64::try_from(LONGEST_NUMBER + pieces.iter().map(usual).sum::<usize>()).unwrap_or(0)
}

fn plain_values(pieces: &[Piece]) -> Option<Vec<ast::ExprId>> {
    const MOST: usize = 8;
    let values = pieces.iter().filter_map(|piece| match piece {
        Piece::Text(_) => None,
        Piece::Value { value, shown: Shown::Plain | Shown::Str, spec, before: None } if spec.is_empty() => {
            Some(Some(*value))
        }
        Piece::Value { .. } => Some(None),
    });
    values.collect::<Option<Vec<_>>>().filter(|values| values.len() <= MOST)
}

fn quick_spec(of: &Type, spec: &str) -> Option<(Helper, [i64; 2])> {
    const WIDEST: i64 = 20;
    const MOST: i64 = 15;
    let short = |digits: &str, most: i64| {
        let is_plain = digits.len() <= 2 && digits.bytes().all(|digit| digit.is_ascii_digit());
        digits.parse().ok().filter(|number| is_plain && *number <= most)
    };
    match of {
        Type::Int => {
            let digits = spec.strip_suffix('d').unwrap_or(spec);
            let fill = if digits.starts_with('0') { '0' } else { ' ' };
            Some((
                functions::FORMAT_PADDED,
                [short(digits.trim_start_matches('0'), WIDEST)?, i64::from(u32::from(fill))],
            ))
        }
        Type::Float => {
            let (width, digits) = spec.strip_suffix('f')?.split_once('.')?;
            let width = if width.is_empty() {
                0
            } else {
                short(width, WIDEST).filter(|_| !width.starts_with('0'))?
            };
            Some((functions::FORMAT_FIXED, [short(digits, MOST)?, width]))
        }
        _ => None,
    }
}

impl FnCx<'_, '_> {
    pub(crate) fn maker(&mut self, span: Span) -> Checked<(LocalId, ExprId, StmtKind)> {
        let decl = self.world.library_class(classes::TEXT_MAKER).ok_or(Failed)?;
        let made = self.made_object(decl, Vec::new(), span)?;
        let of = self.of(made);
        let local = self.hidden(of.clone(), span);
        let maker = self.add(ExprKind::Local(local), of, span);
        Ok((local, maker, StmtKind::Set(local, made)))
    }

    pub(crate) fn made_text(&mut self, maker: ExprId, body: Vec<StmtKind>, span: Span) -> Checked<ExprId> {
        self.ended_text(maker, "done", body, span)
    }

    fn ended_text(&mut self, maker: ExprId, how: &str, body: Vec<StmtKind>, span: Span) -> Checked<ExprId> {
        let done = self.method_of(maker, how).ok_or(Failed)?;
        let text = self.send(done, maker, Vec::new(), span)?;
        let body = body.into_iter().map(|kind| Stmt { kind, span }).collect();
        Ok(self.add(ExprKind::Block(body, text), Type::Str, span))
    }

    pub(super) fn f_string(&mut self, pieces: &[Piece], span: Span) -> Checked<ExprId> {
        if pieces.is_empty() {
            return Ok(self.text_literal("", span));
        }
        if let [Piece::Text(only)] = pieces {
            return Ok(self.text_literal(only, span));
        }
        let mut made = Vec::new();
        if let Some(values) = plain_values(pieces) {
            for value in values {
                made.push(self.expr_shown(value)?);
                if !made.last().is_some_and(|made| matches!(self.of(*made), Type::Str | Type::Int)) {
                    break;
                }
            }
            if made.iter().all(|made| matches!(self.of(*made), Type::Str | Type::Int)) {
                return self.sized_text(pieces, &made, span);
            }
        }
        let mut made = made.into_iter();
        let (_, maker, start) = self.maker(span)?;
        let mut body = vec![start];
        if pieces.len() > 2 {
            let room = self.add(ExprKind::Literal(Literal::Int(room_of(pieces))), Type::Int, span);
            let reserve = self.method_of(maker, methods::RESERVE).ok_or(Failed)?;
            body.push(StmtKind::Expr(self.send(reserve, maker, vec![room], span)?));
        }
        for piece in pieces {
            let early = if matches!(piece, Piece::Value { .. }) { made.next() } else { None };
            body.extend(self.piece(piece, early, maker, span)?);
        }
        self.made_text(maker, body, span)
    }

    fn sized_text(&mut self, pieces: &[Piece], made: &[ExprId], span: Span) -> Checked<ExprId> {
        let mut body = Vec::new();
        let mut reads = Vec::new();
        for value in made {
            let (local, read) = self.lent(*value);
            body.push(self.starts(local, *value));
            reads.push(read);
        }
        let mut reads = reads.into_iter();
        let texts = pieces.iter().filter_map(|piece| match piece {
            Piece::Text(text) => Some(self.text_literal(text, span)),
            Piece::Value { .. } => reads.next(),
        });
        let texts: Vec<ExprId> = texts.collect();
        let (_, maker, start) = self.maker(span)?;
        body.push(start);
        for [text, int] in [["expect", "expect_int"], ["add_text", "add_int"]] {
            for part in &texts {
                let name = if self.of(*part) == Type::Int { int } else { text };
                let put = self.method_of(maker, name).ok_or(Failed)?;
                body.push(StmtKind::Expr(self.send(put, maker, vec![*part], span)?));
            }
            if text == "expect" {
                let start = self.method_of(maker, methods::START).ok_or(Failed)?;
                body.push(StmtKind::Expr(self.send(start, maker, Vec::new(), span)?));
            }
        }
        self.ended_text(maker, "whole", body, span)
    }

    fn piece(
        &mut self,
        piece: &Piece,
        early: Option<ExprId>,
        maker: ExprId,
        span: Span,
    ) -> Checked<Vec<StmtKind>> {
        let mut out = Vec::new();
        let (value, shown, spec, before) = match piece {
            Piece::Text(text) => {
                let text = self.text_literal(text, span);
                return Ok(vec![StmtKind::Expr(self.puts(maker, text, span)?)]);
            }
            Piece::Value { value, shown, spec, before } => (*value, *shown, spec, before),
        };
        if let Some(before) = before {
            let text = self.text_literal(before, span);
            out.push(StmtKind::Expr(self.puts(maker, text, span)?));
        }
        let at = self.exprs[value].span;
        let made = early.map_or_else(|| self.expr_shown(value), Ok)?;
        let shown = if self.asks_type(value).is_some() { Shown::Plain } else { shown };
        let put = if spec.is_empty() {
            self.put_value(made, shown, maker, at)?
        } else {
            let text = self.f_string(spec, at)?;
            self.specified((made, shown), text, maker, at)?
        };
        out.push(StmtKind::Expr(put));
        Ok(out)
    }

    pub(super) fn put_value(
        &mut self,
        made: ExprId,
        shown: Shown,
        maker: ExprId,
        span: Span,
    ) -> Checked<ExprId> {
        if shown == Shown::Plain && self.method_of(made, "__format__").is_some() {
            let empty = self.text_literal("", span);
            return self.specified((made, shown), empty, maker, span);
        }
        match shown {
            Shown::Plain | Shown::Str => self.says_value(made, maker, span),
            Shown::Repr => self.shows(made, maker, span),
            Shown::Ascii => {
                let text = self.ascii(made, span)?;
                self.puts(maker, text, span)
            }
        }
    }

    pub(crate) fn ascii(&mut self, made: ExprId, span: Span) -> Checked<ExprId> {
        let text = self.repr_text(made, span)?;
        self.library(functions::ASCII_TEXT, vec![text], span)
    }

    fn says_value(&mut self, made: ExprId, maker: ExprId, span: Span) -> Checked<ExprId> {
        let made = self.args_shown(made, span)?.unwrap_or(made);
        if self.of(made) == Type::Str {
            return self.puts(maker, made, span);
        }
        if self.method_of(made, "__str__").is_some() || matches!(self.of(made), Type::Union(_)) {
            let text = self.shown_text(made, span)?;
            return self.puts(maker, text, span);
        }
        self.shows(made, maker, span)
    }

    fn known_spec(&self, text: ExprId) -> Option<String> {
        match &self.tree[text].kind {
            ExprKind::Literal(Literal::Str(text)) => Some(text.to_string()),
            _ => None,
        }
    }

    pub(crate) fn specified(
        &mut self,
        (made, shown): (ExprId, Shown),
        text: ExprId,
        maker: ExprId,
        span: Span,
    ) -> Checked<ExprId> {
        let value = match shown {
            Shown::Plain => match self.method_of(made, "__format__") {
                Some(func) => {
                    let text = self.send(func, made, vec![text], span)?;
                    return self.puts(maker, text, span);
                }
                None => made,
            },
            Shown::Repr => self.repr_text(made, span)?,
            Shown::Ascii => self.ascii(made, span)?,
            Shown::Str => self.shown_text(made, span)?,
        };
        let of = self.of(value);
        if self.is_open_union(&of) {
            return self
                .by_member(value, span, |cx, one| cx.specified((one, Shown::Plain), text, maker, span));
        }
        if let Some((name, numbers)) = self.known_spec(text).and_then(|spec| quick_spec(&of, &spec)) {
            let number = |one| self.add(ExprKind::Literal(Literal::Int(one)), Type::Int, span);
            let args = [maker, value].into_iter().chain(numbers.map(number)).collect();
            return self.library(name, args, span);
        }
        if matches!(of, Type::Int | Type::Float | Type::Bool | Type::Str) {
            return self.library_called(&format!("format_{of}"), vec![maker, value, text], span);
        }
        self.no_format(&of, span)
    }
}
