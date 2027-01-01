use types::syntax::diagnostics::{Code, Edit, Fix, Span};
use types::syntax::{self as ast, ExprKind as Ast, Name};
use types::{ExprId, Type};

use crate::Checked;
use crate::context::FnCx;
use declare::name::names::classes;

impl FnCx<'_, '_> {
    fn sequence(&self, of: &Type) -> Option<&'static str> {
        match of {
            Type::Str => Some("string"),
            _ if self.world.args_as(of, classes::BYTES).is_some() => Some("bytes"),
            _ => self.world.args_as(of, classes::LIST).map(|_| "list"),
        }
    }

    pub(crate) fn no_item_read<T>(&mut self, held: &Type, index: ExprId, span: Span) -> Checked<T> {
        let got = self.of(index);
        let Some(what) = self.sequence(held) else {
            let text = format!("cannot read an item of {held} by {got}");
            return self.fail(Code::UnsupportedOperator, span, text);
        };
        let (text, at) = (format!("a {what} index must be int, got {got}"), self.tree[index].span);
        if got == Type::Float {
            let help = "`/` gives a float, also of two ints; divide with `//` for an index";
            return self.fail_with(Code::InvalidIndex, at, text, Fix::help(help));
        }
        self.fail(Code::InvalidIndex, at, text)
    }

    pub(crate) fn no_item_set<T>(&mut self, of: &Type, whole: Span, place: Span) -> Checked<T> {
        let (text, help) = match of {
            _ if self.world.sides_of(of).is_some() || self.world.args_as(of, classes::TUPLE).is_some() => {
                ("a tuple cannot be changed in place", "build a new tuple")
            }
            Type::Str => ("a string cannot be changed in place", "build a new string"),
            _ if self.world.args_as(of, classes::BYTES).is_some() => (
                "bytes cannot be changed in place, as in CPython",
                "build a new bytes, or change a `list[int]` and call `bytes(items)`",
            ),
            _ => {
                let text = format!("cannot set an item of {of}");
                return self.fail(Code::UnsupportedOperator, place, text);
            }
        };
        self.fail_with(Code::InvalidAssignment, whole, text, Fix::help(help))
    }

    pub(super) fn no_copy<T>(&mut self, of: &Type, span: Span) -> Checked<T> {
        let written = self.world.input.sources.text(span);
        let held = written.rsplit_once('.').map_or(written, |(held, _)| held).to_owned();
        let whole = self.exprs.iter().find(|expr| match &expr.kind {
            Ast::Call(call) => self.exprs[call.callee].span == span,
            _ => false,
        });
        let span = whole.map_or(span, |whole| whole.span);
        let copied = self.world.copied();
        let (text, shown, more) = match of {
            Type::Int | Type::Float | Type::Bool => {
                (format!("{of} values are copied automatically"), format!("`{held}` itself"), None)
            }
            Type::Str => ("a str has no `.copy()` in CPython".to_owned(), format!("`str({held})`"), None),
            _ => (
                format!("{of} has no `.copy()` in CPython"),
                format!("`{}({held})`", copied.call),
                copied.import,
            ),
        };
        let text_now = shown.split('`').nth(1).unwrap_or(&held).to_owned();
        let edits = std::iter::once(Edit { span, text: text_now }).chain(more).collect();
        self.fail_with(Code::InvalidCopy, span, text, Fix::unsafe_one(format!("use {shown}"), edits))
    }

    pub(crate) fn is_unheard(&self, name: &Name) -> bool {
        !self.names.contains_key(name)
            && !self.stored.contains(name)
            && self.nested_named(name).is_none()
            && self.module_value(name).is_none()
            && self.world.bound(self.scope.unit, name).is_none()
            && !self.world.is_lacked(self.scope.unit, name)
    }

    pub(crate) fn no_error<T>(&mut self, name: &Name, span: Span) -> Checked<T> {
        let text = format!("`{name}` is not an exception typethon knows");
        let help = Fix::help("catch or raise an exception of Python, or a class that extends `Exception`");
        self.fail_with(Code::InvalidRaise, span, text, help)
    }

    pub(crate) fn no_format<T>(&mut self, of: &Type, span: Span) -> Checked<T> {
        let holds = |one: Span| one.file == span.file && one.start < span.start && span.end < one.end;
        let texts = self.exprs.iter().filter(|expr| matches!(expr.kind, Ast::Text(_)) && holds(expr.span));
        let span = texts.map(|expr| expr.span).min_by_key(|one| one.end - one.start).unwrap_or(span);
        if self.is_error(of)? {
            let text = "a caught exception takes no format spec, as CPython's exceptions do not";
            return self.fail(Code::InvalidFormat, span, text);
        }
        let text = format!("{of} takes no format spec, as in CPython");
        self.fail_with(Code::InvalidFormat, span, text, Fix::help("write `!s` to format its text"))
    }

    pub(crate) fn no_mixed_results<T>(
        &mut self,
        runner: ast::ExprId,
        args: &[Type],
        span: Span,
    ) -> Checked<T> {
        let shown: Vec<String> = args.iter().map(ToString::to_string).collect();
        let runner = self.world.text(self.scope.unit, runner);
        let text = format!("`{runner}` of {} gives a list of mixed types in CPython", shown.join(", "));
        let help = Fix::help("unpack the results, as in `a, b = await asyncio.gather(f(), g())`");
        let is_awaited =
            |one: &&ast::Expr| matches!(&one.kind, Ast::Await(of) if self.exprs[*of].span == span);
        let span = self.exprs.iter().find(is_awaited).map_or(span, |one| one.span);
        self.fail_with(Code::InvalidAsync, span, text, help)
    }

    pub(crate) fn no_receiver<T>(&mut self, written: &str, span: Span) -> Checked<T> {
        let text = format!("`{written}` is not a static method");
        self.fail_with(Code::InvalidCall, span, text, Fix::help("call it on an instance"))
    }
}
