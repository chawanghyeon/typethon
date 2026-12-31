use types::syntax::diagnostics::{Code, Span};
use types::syntax::{Piece, Shown};
use types::{ExprId, ExprKind, LocalId, Stmt, StmtKind, Type};

use crate::context::FnCx;
use crate::{Checked, Failed};

impl FnCx<'_, '_> {
    pub(crate) fn maker(&mut self, span: Span) -> Checked<(LocalId, ExprId, StmtKind)> {
        let decl = self.world.library_class("TextMaker").ok_or(Failed)?;
        let made = self.made_object(decl, Vec::new(), span)?;
        let of = self.of(made);
        let local = self.hidden(of.clone(), span);
        let maker = self.add(ExprKind::Local(local), of, span);
        Ok((local, maker, StmtKind::Set(local, made)))
    }

    pub(crate) fn made_text(&mut self, maker: ExprId, body: Vec<StmtKind>, span: Span) -> Checked<ExprId> {
        let done = self.method_of(maker, "done").ok_or(Failed)?;
        let text = self.send(done, maker, Vec::new(), span)?;
        let body = body.into_iter().map(|kind| Stmt { kind, span }).collect();
        Ok(self.add(ExprKind::Block(body, text), Type::Str, span))
    }

    pub(crate) fn f_string(&mut self, pieces: &[Piece], span: Span) -> Checked<ExprId> {
        if pieces.is_empty() {
            return Ok(self.text_literal("", span));
        }
        if let [Piece::Text(only)] = pieces {
            return Ok(self.text_literal(only, span));
        }
        let (_, maker, start) = self.maker(span)?;
        let mut body = vec![start];
        for piece in pieces {
            body.extend(self.piece(piece, maker, span)?);
        }
        self.made_text(maker, body, span)
    }

    fn piece(&mut self, piece: &Piece, maker: ExprId, span: Span) -> Checked<Vec<StmtKind>> {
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
        let made = self.expr_shown(value)?;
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

    pub(crate) fn put_value(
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
        self.library("ascii_text", vec![text], span)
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
        if matches!(of, Type::Int | Type::Float | Type::Bool | Type::Str) {
            return self.library(&format!("format_{of}"), vec![maker, value, text], span);
        }
        self.fail(Code::UnsupportedOperator, span, format!("{of} takes no format spec"))
    }
}
