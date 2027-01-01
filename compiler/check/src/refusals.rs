use types::syntax::diagnostics::{Code, Edit, Fix, Span};
use types::syntax::{self as ast, ExprKind as Ast, Name, StmtKind as Written};
use types::{ExprId, Type};

use crate::Checked;
use crate::context::FnCx;

const IN_SIGNATURES: [&str; 3] = ["borrow", "inout", "own"];

pub(crate) const MISPLACED: [(&str, &str); 3] = [
    ("borrow", "`borrow[...]` is written around the whole result of a function, and nowhere else"),
    ("inout", "`inout[...]` is written around the whole type of a parameter, and nowhere else"),
    ("own", "`own[...]` is written around the whole type of a parameter, and nowhere else"),
];

impl FnCx<'_, '_> {
    pub(crate) fn refused_call(&mut self, name: &Name, call: &ast::Call, span: Span) -> Checked<ExprId> {
        let what = self.world.special(self.scope.unit, name);
        let what = what.as_deref().unwrap_or(name);
        if let ([value], true) = (call.args.as_slice(), IN_SIGNATURES.contains(&what)) {
            let inner = self.world.text(self.scope.unit, *value).to_owned();
            let text =
                format!("`{what}` stands only in a signature, where it tells every caller the contract");
            let edit = Edit { span, text: inner.clone() };
            let fix = Fix::safe(format!("write the value itself: `{inner}`"), vec![edit]);
            return self.fail_with(Code::UnsupportedSyntax, span, text, fix);
        }
        if what == "TypedDict" {
            let text = "a `TypedDict` is a class, whose fields each have a written type";
            let fix = Fix::help("write `class NAME(TypedDict):` with one line `key: TYPE` for each key");
            return self.fail_with(Code::UnsupportedSyntax, span, text, fix);
        }
        self.unsupported(&format!("`{name}`"), span)
    }

    pub(crate) fn no_key_function(&mut self, held: ExprId, span: Span) -> Checked<ExprId> {
        let text = format!("this must be a function that is called with each item, got {}", self.of(held));
        let fix = Fix::help("write a lambda, or the name of a function or a method");
        self.fail_with(Code::InvalidArgumentType, span, text, fix)
    }

    pub(crate) fn other_result(&mut self, name: &str, made: ExprId, span: Span) -> Checked<ExprId> {
        let of = self.of(made);
        let text =
            format!("`{name}` changes its object and returns `self`, and this one may return another {of}");
        let fix = Fix::help(
            "end every path of it with `return self`; for a new object define the method without the `i`, as `__add__`, which `x += y` calls where a class has no `__iadd__`",
        );
        self.fail_with(Code::InvalidReturnType, span, text, fix)
    }

    pub(crate) fn no_such_place(&mut self, all: &[Type], span: Span) -> Checked<ExprId> {
        let is_one = all.windows(2).all(|two| two[0] == two[1]);
        let (why, help) = if is_one {
            ("its items can change, so each has one name", "give it the type `tuple[T, ...]`, or use a list")
        } else {
            (
                "its items have different types",
                "read it with a number written out, or keep items of one type in a list",
            )
        };
        let of = Type::Tuple(all.iter().cloned().collect());
        let text = format!("the position in {of} must be a number written in the program, because {why}");
        self.fail_with(Code::InvalidIndex, span, text, Fix::help(help))
    }

    pub(crate) fn unknown_statement<T>(&mut self, stmt: &ast::Stmt) -> Checked<T> {
        if !matches!(stmt.kind, Written::Import(_)) {
            return self.unsupported("this statement here", stmt.span);
        }
        let text = "an import in a branch or a loop gives its name on some paths only, and every name is known when the program compiles";
        let fix = Fix::help("move it to the top of the file, or to the first lines of the function");
        self.fail_with(Code::UnsupportedSyntax, stmt.span, text, fix)
    }

    pub(crate) fn hidden_variable<T>(&mut self, name: &Name, inner: &Name, span: Span) -> Checked<T> {
        let text = format!(
            "`{inner}` reads the `{name}` outside this function, which has another `{name}` of its own"
        );
        let fix = Fix::help(format!("rename one of the two variables `{name}`"));
        self.fail_with(Code::NameConflict, span, text, fix)
    }

    pub(crate) fn no_written_expr(&mut self, id: ast::ExprId, span: Span) -> Checked<ExprId> {
        if let Ast::Half = self.exprs[id].kind {
            let text = "half of a surrogate pair is no character, and a `str` holds characters only, as UTF-8 has no form for it";
            let fix = Fix::help(
                "write the character itself, as `\\U0001f600`, or the replacement character `\\ufffd`",
            );
            return self.fail_with(Code::InvalidSyntax, span, text, fix);
        }
        self.unsupported("this expression", span)
    }

    pub(crate) fn not_in_tuple(&mut self, of: &Type, span: Span) -> Checked<ExprId> {
        let text =
            format!("`astuple` of a field that is {of}: CPython puts a deep copy of the object in the tuple");
        let fix = Fix::help(
            "give `astuple` a dataclass whose fields are values that never change or such dataclasses, or write the tuple out, as `(x.name, len(x.items))`",
        );
        self.fail_with(Code::InvalidArgumentType, span, text, fix)
    }
}
