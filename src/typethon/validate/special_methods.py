import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    Applicability,
    CompileError,
    Edit,
    Fix,
    Span,
    deleted_lines,
    error_at,
    help_only,
    span_of,
    written_after,
)
from typethon.syntax.expressions import is_not, named
from typethon.syntax.names import read_names

EXITS = ("__exit__", "__aexit__")
EXIT_NAMES = ("exc_type", "exc", "tb")
TAKE_THREE = help_only("take `exc_type: object, exc: object, tb: object`")
OF_EQUAL = "leave it out: `!=` is `==` turned around, as in CPython"
OPERATOR = "give it a name, such as `shifted`, and call it where the operator stands"
IN_PLACE = "write `x = x + y` with `__add__` or the like, or a method that changes the object"
NAMED_FIELDS = "give each field a name in `__init__`, or keep a `dict` in a field and read it with a method"
CHECKED_CHANGE = "write a method, or a `@property` with a setter, for the field it watches"
DESCRIPTOR = "write a `@property` in each class that has the field"
UNPICKLED = "leave it out: typethon does not pickle objects"
PICKLING = ("__getstate__", "__setstate__", "__reduce_ex__", "__getnewargs__")
COPIED_WHOLE = "leave it out: `copy.deepcopy` copies every field of an object"
UNSEEN = "leave it out: no function of typethon calls it"
INSPECTED = ("__dir__", "__sizeof__")
SHIFTS = ("lshift", "rshift")
ARITHMETIC = ("add", "sub", "mul", "truediv", "floordiv", "mod", "pow", "matmul", "and", "or", "xor", *SHIFTS)
ADVICE = {
    "__ne__": OF_EQUAL,
    "__hash__": "leave it out, and use a tuple of the fields that tell two objects apart as the dict key or set item",
    "__next__": "write `__iter__` as a generator that yields each item, and loop over the object",
    "__reversed__": "write a method that yields the items from the last to the first, and loop over its call",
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
    **{f"__i{name}__": IN_PLACE for name in ARITHMETIC},
}


def negates_equal(method: ast.FunctionDef) -> bool:
    first, params = method.body[0], method.args.args
    value = first.value if isinstance(first, ast.Return) and len(method.body) == 1 else None
    if value is None or not is_not(value) or len(params) != 2 or method.decorator_list:
        return False
    test = value.operand
    if not isinstance(test, ast.Compare) or len(test.ops) != 1 or not isinstance(test.ops[0], ast.Eq):
        return False
    return named(test.left, (params[0].arg,)) and named(test.comparators[0], (params[1].arg,))


def refused_method(method: ast.FunctionDef, alone: bool) -> CompileError:
    own = f"give it a name without underscores, such as `{method.name.strip('_')}`, and call it by that name"
    fix = help_only(ADVICE.get(method.name, own))
    if method.name == "__ne__" and negates_equal(method) and not alone:
        fix = Fix(OF_EQUAL, Applicability.SAFE, (deleted_lines(method),))
    elif method.name in (*PICKLING, *INSPECTED) and not alone:
        fix = Fix(ADVICE[method.name], Applicability.UNSAFE, (deleted_lines(method),))
    return error_at(method, Code.UNSUPPORTED_SYNTAX, f"special method `{method.name}` is not supported", fix)


def exit_names(method: ast.FunctionDef) -> list[str]:
    read = set().union(*(read_names(s) for s in method.body)) | {a.arg for a in method.args.args}
    given = [name if name not in read else f"{name}_" for name in EXIT_NAMES]
    return given[len(method.args.args) - 1 :]


def packed_exit(method: ast.FunctionDef, packed: ast.arg) -> Fix:
    span, text = span_of(packed), ", ".join(f"{name}: object" for name in exit_names(method))
    if any(packed.arg in read_names(s) for s in method.body):
        return help_only(f"write `{text}` in place of `*{packed.arg}`, and test one with `is None`")
    whole = Span(span.line, span.col - 1, span.end_line, span.end_col, span.file)
    return Fix(f"write `{text}`", Applicability.SAFE, (Edit(whole, text),))


def validate_exit(method: ast.FunctionDef) -> None:
    a = method.args
    if len(a.args) != 4 or a.vararg or a.kwarg or a.kwonlyargs or a.defaults:
        fits = a.vararg is not None and 0 < len(a.args) < 4 and not (a.kwarg or a.kwonlyargs or a.defaults)
        raise error_at(
            method,
            Code.INVALID_ARGUMENTS,
            f"`{method.name}` takes `self` and the three arguments CPython passes: type, value and traceback",
            packed_exit(method, a.vararg) if fits and a.vararg else TAKE_THREE,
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
