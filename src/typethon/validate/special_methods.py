import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    Applicability,
    CompileError,
    Fix,
    deleted_lines,
    error_at,
    help_only,
    written_after,
)
from typethon.syntax.astutil import placed
from typethon.syntax.expressions import int_literal, named
from typethon.syntax.names import read_names
from typethon.syntax.new_nodes import loaded, tuple_of
from typethon.syntax.statements import replaced_in
from typethon.syntax.walk import Transformer, copied

EXITS = ("__exit__", "__aexit__")
EXIT_NAMES = ("exc_type", "exc", "tb")
TAKE_THREE = help_only("take `exc_type: object, exc: object, tb: object`")
OPERATOR = "give it a name, such as `shifted`, and call it where the operator stands"
NAMED_FIELDS = "give each field a name in `__init__`, or keep a `dict` in a field and read it with a method"
CHECKED_CHANGE = "write a method, or a `@property` with a setter, for the field it watches"
DESCRIPTOR = "write a `@property` in each class that has the field"
UNPICKLED = "leave it out: typethon does not pickle objects"
PICKLING = ("__getstate__", "__setstate__", "__reduce_ex__", "__getnewargs__")
COPIED_WHOLE = "leave it out: `copy.deepcopy` copies every field of an object"
UNSEEN = "leave it out: no function of typethon calls it"
INSPECTED = ("__dir__", "__sizeof__")
SHIFTS = ("lshift", "rshift")
ADVICE = {
    "__hash__": "leave it out, and use a tuple of the fields that tell two objects apart as the dict key or set item",
    "__missing__": "use `collections.defaultdict`, or test `key in d` before the read",
    "__index__": "write `__int__`, and call `int(x)` where a number is needed",
    "__await__": "write an `async def` method, and await its call",
    "__fspath__": "write a method that gives the path as a `str`, and pass its call",
    "__new__": "set the fields in `__init__`, or write a `@classmethod` that builds the object",
    "__class_getitem__": "derive the class from `Generic[T]`",
    "__init_subclass__": "write a function, and call it once for each subclass",
    **dict.fromkeys(("__copy__", "__deepcopy__"), COPIED_WHOLE),
    **dict.fromkeys(("__getattr__", "__getattribute__"), NAMED_FIELDS),
    **dict.fromkeys(("__setattr__", "__delattr__"), CHECKED_CHANGE),
    **dict.fromkeys(("__get__", "__set__", "__delete__", "__set_name__"), DESCRIPTOR),
    **dict.fromkeys(PICKLING, UNPICKLED),
    **dict.fromkeys(INSPECTED, UNSEEN),
    **{f"__{prefix}{name}__": OPERATOR for prefix in ("", "r") for name in SHIFTS},
}


def refused_method(method: ast.FunctionDef, kept: bool) -> CompileError:
    own = f"give it a name without underscores, such as `{method.name.strip('_')}`, and call it by that name"
    fix = help_only(ADVICE.get(method.name, own))
    if method.name in (*PICKLING, *INSPECTED):
        gone = Fix(ADVICE[method.name], Applicability.UNSAFE, (deleted_lines(method),))
        fix = help_only(own) if kept else gone
    return error_at(method, Code.UNSUPPORTED_SYNTAX, f"special method `{method.name}` is not supported", fix)


def exit_names(method: ast.FunctionDef) -> list[str]:
    read = set().union(*(read_names(s) for s in method.body)) | {a.arg for a in method.args.args}
    given = [name if name not in read else f"{name}_" for name in EXIT_NAMES]
    return given[len(method.args.args) - 1 :]


class ExitArguments(Transformer):
    def __init__(self, packed: str, names: list[str]) -> None:
        self.packed = packed
        self.names = names

    def parts(self, at: ast.AST) -> list[ast.expr]:
        return [loaded(name, at) for name in self.names]

    def visit_Subscript(self, node: ast.Subscript) -> ast.expr:
        k = int_literal(node.slice) if named(node.value, (self.packed,)) else None
        if k is not None and -len(self.names) <= k < len(self.names):
            return self.parts(node)[k]
        self.generic_visit(node)
        return node

    def visit_Call(self, node: ast.Call) -> ast.expr:
        node.args = [
            part
            for a in node.args
            for part in (self.parts(a) if isinstance(a, ast.Starred) and named(a.value, (self.packed,)) else [a])
        ]
        self.generic_visit(node)
        return node

    def visit_Name(self, node: ast.Name) -> ast.expr:
        read = node.id == self.packed and isinstance(node.ctx, ast.Load)
        return tuple_of(self.parts(node), node) if read else node


def unpacked_exit(method: ast.FunctionDef, packed: ast.arg) -> None:
    if packed.annotation is None:
        text = f"*{packed.arg}: object"
        fix = Fix(f"write `{text}`", Applicability.SAFE, (written_after(packed, ": object"),))
        raise error_at(packed, Code.MISSING_ANNOTATION, f"parameter `*{packed.arg}` needs a type annotation", fix)
    names = exit_names(method)
    method.args.args += [placed(ast.arg(name, copied(packed.annotation)), packed) for name in names]
    method.args.vararg = None
    method.body = replaced_in(method.body, ExitArguments(packed.arg, names))


def validate_exit(method: ast.FunctionDef) -> None:
    a = method.args
    if a.vararg is not None and 0 < len(a.args) < 4 and not (a.kwarg or a.kwonlyargs or a.defaults):
        unpacked_exit(method, a.vararg)
    if len(a.args) != 4 or a.vararg or a.kwarg or a.kwonlyargs or a.defaults:
        raise error_at(
            method,
            Code.INVALID_ARGUMENTS,
            f"`{method.name}` takes `self` and the three arguments CPython passes: type, value and traceback",
            TAKE_THREE,
        )
    untyped = [arg for arg in a.args[1:] if arg.annotation is None]
    if untyped:
        raise error_at(
            untyped[0],
            Code.MISSING_ANNOTATION,
            f"parameter `{untyped[0].arg}` needs a type annotation",
            Fix(
                f"write `{', '.join(f'{arg.arg}: object' for arg in untyped)}`",
                Applicability.SAFE,
                tuple(written_after(arg, ": object") for arg in untyped),
            ),
        )
