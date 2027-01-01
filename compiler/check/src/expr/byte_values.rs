use types::syntax::diagnostics::{Code, Span};
use types::syntax::{self as ast, Many};
use types::{ExprId, Type};

use crate::context::FnCx;
use crate::expr::displays::Step;
use crate::{Checked, Failed};
use declare::class::data::word;
use declare::name::names::{classes, functions, methods};

const ARRAY: &str = "bytearray";

impl FnCx<'_, '_> {
    pub(super) fn bytes_of(&mut self, items: ast::ExprId, call: &ast::Call, span: Span) -> Checked<ExprId> {
        self.bytes_read(items, call, "bytes", span)
    }

    pub(super) fn bytearray_of(
        &mut self,
        items: ast::ExprId,
        call: &ast::Call,
        span: Span,
    ) -> Checked<ExprId> {
        let part = self.bytes_read(items, call, "byte", span)?;
        self.library(functions::BYTEARRAY_OF, vec![part], span)
    }

    fn bytes_read(
        &mut self,
        items: ast::ExprId,
        call: &ast::Call,
        kind: &str,
        span: Span,
    ) -> Checked<ExprId> {
        if let Some(part) = self.bytes_stepped(items, kind, span)? {
            return Ok(part);
        }
        let made = self.ints_or(items)?;
        match self.of(made) {
            Type::Str => self.text_encoded(made, call, span),
            Type::Int => self.library(functions::BYTES_ZEROS, vec![made], span),
            _ => self.bytes_in(made, kind, span),
        }
    }

    fn bytes_stepped(&mut self, items: ast::ExprId, kind: &str, span: Span) -> Checked<Option<ExprId>> {
        if !self.reads_here(items) {
            return Ok(None);
        }
        let step = self.steps_over(items, span)?;
        self.bytes_gathered(step, kind, self.exprs[items].span).map(Some)
    }

    fn ints_or(&mut self, items: ast::ExprId) -> Checked<ExprId> {
        if !matches!(&self.exprs[items].kind, ast::ExprKind::List(all) if all.is_empty()) {
            return self.expr(items);
        }
        let list = self.world.library_class(classes::LIST).ok_or(Failed)?;
        let wanted = self.world.class_type(list, vec![Type::Int]);
        self.expected(items, Some(&wanted))
    }

    fn text_encoded(&mut self, text: ExprId, call: &ast::Call, span: Span) -> Checked<ExprId> {
        let encoding = call.args.get(1).copied().or(word(call, "encoding"));
        let Some(encoding) = encoding else {
            return self.fail(Code::InvalidArguments, span, "string argument without an encoding");
        };
        let errors = call.args.get(2).copied().or(word(call, "errors"));
        let mut given = vec![text];
        for one in [Some(encoding), errors].into_iter().flatten() {
            given.push(self.text_named(one)?);
        }
        self.library(functions::STR_ENCODE, given, span)
    }

    fn text_named(&mut self, id: ast::ExprId) -> Checked<ExprId> {
        let made = self.expr(id)?;
        match self.fitted(made, &Type::Str) {
            Some(made) => Ok(made),
            None => {
                let text =
                    format!("the name of an encoding or of an error handler is str, got {}", self.of(made));
                self.fail(Code::InvalidArgumentType, self.exprs[id].span, text)
            }
        }
    }

    fn bytes_gathered(&mut self, mut step: Step, kind: &str, span: Span) -> Checked<ExprId> {
        let item = step.only()?;
        let item = self.counts(item);
        let of = self.of(item);
        if !matches!(of, Type::Int | Type::Unknown | Type::Never) {
            let text = format!("a byte is an int from 0 to 255, got {of}");
            return self.fail(Code::InvalidArgumentType, span, text);
        }
        step.made = vec![item];
        let list = self.gathered(Many::List, step, None, span)?;
        let kind = self.text_literal(kind, span);
        self.library(functions::BYTES_FROM, vec![list, kind], span)
    }

    fn bytes_in(&mut self, made: ExprId, kind: &str, span: Span) -> Checked<ExprId> {
        if let Some(func) = self.method_of(made, "__bytes__") {
            return self.send(func, made, Vec::new(), span);
        }
        let of = self.of(made);
        if of.is_register() || of == Type::Str {
            let text = format!("bytes are made from `bytes`, a `bytearray` or an iterable of ints, got {of}");
            return self.fail(Code::InvalidArgumentType, self.tree[made].span, text);
        }
        let source = self.object_source(made, span)?;
        let step = self.step_of(source, span);
        self.bytes_gathered(step, kind, self.tree[made].span)
    }

    pub(crate) fn is_bytearray(&self, of: &Type) -> bool {
        self.world.args_as(of, ARRAY).is_some()
    }

    pub(super) fn as_bytes(&mut self, one: ExprId, other: ExprId) -> Checked<ExprId> {
        let is_mixed =
            self.is_bytearray(&self.of(one)) && self.world.args_as(&self.of(other), classes::BYTES).is_some();
        if is_mixed { self.part_of(one, methods::SEEN, Vec::new(), self.tree[one].span) } else { Ok(one) }
    }

    pub(super) fn bytes_taken(&mut self, value: ExprId, span: Span) -> Checked<ExprId> {
        self.bytes_in(value, "byte", span)
    }

    pub(crate) fn bytes_added(
        &mut self,
        into: ExprId,
        items: ast::ExprId,
        span: Span,
    ) -> Checked<Option<ExprId>> {
        self.changeable(into)?;
        let part = match self.bytes_stepped(items, "byte", span)? {
            Some(part) => part,
            None => {
                let made = self.ints_or(items)?;
                self.bytes_taken(made, span)?
            }
        };
        self.part_of(into, methods::ADD_BYTES, vec![part], span).map(Some)
    }
}
