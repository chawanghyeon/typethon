use types::syntax::diagnostics::{Code, Fix, Span};
use types::syntax::{self as ast, Binary};
use types::{ExprId, StmtKind, Type};

use crate::context::FnCx;
use crate::stmt::sources::wrapped;
use crate::{Checked, Failed};
use declare::class::data::word;
use declare::world::PROGRAM;

impl FnCx<'_, '_> {
    fn start_of(&mut self, of: &Type) -> Option<String> {
        let adds = of.class().and_then(|class| self.world.find_method(class, "__radd__"));
        let counts = adds.is_some_and(|(unit, _)| unit != PROGRAM);
        match of {
            _ if !self.scope.in_program() => None,
            Type::Float => Some("0.0".to_owned()),
            _ if counts => Some(format!("{of}(0)")),
            _ => None,
        }
    }

    fn no_start(&mut self, (of, start): (&Type, &str), call: &ast::Call, span: Span) -> Checked<ExprId> {
        let text = format!(
            "a {of} sum needs a start, like `sum(xs, {start})`; CPython gives the int 0 for no items"
        );
        let mut edits = self.given_last(call, span, start);
        edits.extend(self.world.type_imports(0, start));
        let fix = Fix::unsafe_one(format!("give the start: `{start}`"), edits);
        self.fail_with(Code::InvalidArgumentType, span, text, fix)
    }

    pub(super) fn sum(&mut self, items: ast::ExprId, call: &ast::Call, span: Span) -> Checked<ExprId> {
        let step = self.steps_over(items, span)?;
        let item = step.only()?;
        let item = self.counts(item);
        let of = self.of(item);
        self.must_add(&of, items, span)?;
        let start = match call.args.get(1).copied().or(word(call, "start")) {
            Some(start) => self.expr(start)?,
            None => match self.start_of(&of) {
                Some(start) => return self.no_start((&of, &start), call, span),
                None => self.literal_int(0, span),
            },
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
}
