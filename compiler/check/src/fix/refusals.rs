use types::syntax::diagnostics::{Code, Edit, Fix, Span};
use types::syntax::{self as ast, ExprKind as Ast, Name, StmtKind as Written};
use types::{ClassId, ExprId, Type};

use crate::Checked;
use crate::context::FnCx;

const IN_SIGNATURES: [&str; 3] = ["borrow", "inout", "own"];

pub(crate) const LEFT_OUT: [(&str, &str, &str); 4] = [
    (
        "NotImplemented",
        "`NotImplemented` asks Python to try the other operand, and typethon picks the method by the written types",
        "give the parameter the type the method takes; a call with another type is refused when it compiles",
    ),
    (
        "object",
        "an `object()` has no type that tells it from another value",
        "write a class for the mark, as `class Missing:`, or use `None`",
    ),
    (
        "type",
        "`type` makes a class while the program runs, and every class is known when it compiles",
        "write the class with `class`; `type(x)` of one value is compared with `==` or read as `type(x).__name__`",
    ),
    (
        "vars",
        "`vars` gives the fields of an object by name, and they are known when the program compiles",
        "read each field, or write a dataclass and use `asdict`",
    ),
];

impl FnCx<'_, '_> {
    pub(crate) fn no_member<T>(&mut self, unit: usize, name: &Name, span: Span) -> Checked<T> {
        let module = self.world.module_named(unit).ok_or(crate::Failed)?;
        if let Some(text) = self.world.lack_read(&module, name) {
            return self.fail(Code::UnsupportedSyntax, span, text);
        }
        self.unsupported(&format!("`{module}.{name}`"), span)
    }

    pub(crate) fn changed_slice<T>(&mut self, span: Span) -> Checked<T> {
        let text = "a slice can be assigned or deleted, and not changed with an operator";
        self.fail_with(Code::UnsupportedSyntax, span, text, Fix::help("write `xs[a:b] = xs[a:b] + ys`"))
    }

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
        self.no_call_of(name, span)
    }

    fn no_call_of<T>(&mut self, name: &str, span: Span) -> Checked<T> {
        if name != "ParamSpec" {
            return self.unsupported(&format!("`{name}`"), span);
        }
        let text =
            "`ParamSpec` stands for the parameters of a function only in a decorator written as `@name`";
        let help = "write such a decorator above each function, and let its wrapper only hand `*args, **kwargs` on; anywhere else, write the types of the parameters: `Callable[[int], str]`";
        self.fail_with(Code::UnsupportedSyntax, span, text, Fix::help(help))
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

    pub(crate) fn open_strict(&mut self, span: Span) -> Checked<bool> {
        let text = "`strict` of `zip` must be written out as `True` or `False`, because the loop is compiled for one of them";
        let fix = Fix::help("write one loop for each in an `if`, or compare the lengths before the loop");
        self.fail_with(Code::InvalidArgumentType, span, text, fix)
    }

    pub(crate) fn maybe_below(
        &mut self,
        (class, name): (ClassId, &Name),
        of: &Type,
        span: Span,
    ) -> Checked<ExprId> {
        let own = self.world.classes[class].name.clone();
        let text = format!(
            "`{own}.{name}` is compiled for a {own} alone, and this {of} may be an object of a subclass"
        );
        let fix = Fix::help(format!(
            "call `{name}` on the object, which runs the method of its own class, or move what every class shares into a function"
        ));
        self.fail_with(Code::InvalidCall, span, text, fix)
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
        if let Ast::Ellipsis = self.exprs[id].kind {
            let text = "a body of `...` gives no value, and this function has a result";
            let fix = Fix::help(
                "write `@abstractmethod` above it, in a class that extends `ABC`, or write its body",
            );
            return self.fail_with(Code::InvalidReturnType, span, text, fix);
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
