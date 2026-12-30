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
        let made = self.expr(value)?;
        if !spec.is_empty() {
            out.push(StmtKind::Expr(self.specified(made, shown, spec, maker)?));
            return Ok(out);
        }
        out.push(StmtKind::Expr(match shown {
            Shown::Plain | Shown::Str => self.says_value(made, maker, at)?,
            Shown::Repr => self.shows(made, maker, at)?,
            Shown::Ascii => return self.unsupported("`!a`", at),
        }));
        Ok(out)
    }

    fn says_value(&mut self, made: ExprId, maker: ExprId, span: Span) -> Checked<ExprId> {
        if self.of(made) == Type::Str {
            return self.puts(maker, made, span);
        }
        if self.method_of(made, "__str__").is_some() || matches!(self.of(made), Type::Union(_)) {
            let text = self.shown_text(made, span)?;
            return self.puts(maker, text, span);
        }
        self.shows(made, maker, span)
    }

    fn specified(&mut self, made: ExprId, shown: Shown, spec: &[Piece], maker: ExprId) -> Checked<ExprId> {
        let span = self.tree[made].span;
        let text = self.f_string(spec, span)?;
        let is_member = self.of(made).class().is_some_and(|class| self.world.members_of(class).is_some());
        let made = self.plain(made)?;
        let value = match shown {
            Shown::Plain if is_member && self.of(made).class().is_some() => self.shown_text(made, span)?,
            Shown::Plain => made,
            Shown::Repr => self.repr_text(made, span)?,
            _ => self.shown_text(made, span)?,
        };
        let of = self.of(value);
        if matches!(of, Type::Int | Type::Float | Type::Bool | Type::Str) {
            return self.library(&format!("format_{of}"), vec![maker, value, text], span);
        }
        if let Some(func) = self.method_of(value, "__format__") {
            let text = self.send(func, value, vec![text], span)?;
            return self.puts(maker, text, span);
        }
        self.fail(Code::UnsupportedOperator, span, format!("{of} takes no format spec"))
    }
}
