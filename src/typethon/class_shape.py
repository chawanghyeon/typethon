import ast
from collections.abc import Container
from dataclasses import dataclass
from typing import TypeGuard

from typethon.astutil import (
    field_name,
    generic_name,
    generic_params,
    is_coroutine,
    loaded,
    named,
    named_base,
    placed,
    tree_text,
    union_parts,
)
from typethon.codes import Code
from typethon.dataclass_shape import class_options, field_info
from typethon.errors import (
    error_at,
    help_only,
)
from typethon.program import Enumeration
from typethon.special import SPECIAL
from typethon.types import EXCEPTIONS


@dataclass
class Constant:
    value: ast.expr
    annotation: ast.expr | None


def methods_of(classes: list[ast.ClassDef]) -> list[ast.FunctionDef]:
    return [item for c in classes for item in c.body if isinstance(item, ast.FunctionDef)]


def members(cls: ast.ClassDef) -> dict[str, ast.FunctionDef]:
    return {item.name: item for item in cls.body if isinstance(item, ast.FunctionDef)}


def constant(node: ast.stmt) -> tuple[str, Constant] | None:
    if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
        return node.targets[0].id, Constant(node.value, None)
    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.value is not None:
        return node.target.id, Constant(node.value, final_type(node.annotation))
    return None


def changes_self(method: ast.FunctionDef) -> None:
    receiver = method.args.args[0] if method.args.args else None
    if receiver is not None and receiver.annotation is None:
        parts = [loaded(name, receiver) for name in ("inout", "Self")]
        receiver.annotation = placed(ast.Subscript(parts[0], parts[1], ast.Load()), receiver)


def type_annotations(tree: ast.AST) -> list[ast.expr]:
    nodes = list(ast.walk(tree))
    notes = [n.annotation for n in nodes if isinstance(n, ast.arg | ast.AnnAssign)]
    notes += [n.returns for n in nodes if isinstance(n, ast.FunctionDef)]
    return [note for note in notes if note is not None]


TYPE_FORMS = (
    "list",
    "dict",
    "set",
    "tuple",
    "Optional",
    "Union",
    "Literal",
    "Annotated",
    "Callable",
    "Sequence",
    "Iterable",
    "Iterator",
    "Mapping",
)
TYPE_STATEMENT: type | None = getattr(ast, "TypeAlias", None)


def declared_alias(node: ast.stmt) -> tuple[str, ast.expr, bool] | None:
    if TYPE_STATEMENT is not None and isinstance(node, TYPE_STATEMENT):
        fields = vars(node)
        return fields["name"].id, fields["value"], bool(fields["type_params"])
    if isinstance(node, ast.AnnAssign) and named(node.annotation, ("TypeAlias",)) and node.value is not None:
        return (node.target.id, node.value, False) if isinstance(node.target, ast.Name) else None
    return None


def new_type_call(node: ast.stmt) -> tuple[str, ast.Call] | None:
    found = constant(node)
    if found is None or not isinstance(found[1].value, ast.Call) or not named(found[1].value.func, ("NewType",)):
        return None
    return found[0], found[1].value


def is_type_form(value: ast.expr, known: Container[str]) -> bool:
    if isinstance(value, ast.Name):
        return value.id in known
    parts = union_parts(value)
    if parts is not None:
        return not all(map(is_none, parts)) and all(is_none(p) or is_type_form(p, known) for p in parts)
    name = generic_name(value)
    return name is not None and (name in known or name in TYPE_FORMS)


def final_type(annotation: ast.expr) -> ast.expr | None:
    if isinstance(annotation, ast.Name) and annotation.id == "Final":
        return None
    if isinstance(annotation, ast.Subscript) and final_type(annotation.value) is None:
        return annotation.slice
    return annotation


def is_record(node: ast.ClassDef) -> bool:
    return based_on(node, "NamedTuple")


def validate_record(node: ast.ClassDef) -> ast.ClassDef:
    single_base(node, "a NamedTuple", "NamedTuple")
    defaulted = None
    for item in node.body:
        if not is_field(item):
            raise error_at(
                item,
                Code.UNSUPPORTED_SYNTAX,
                "a NamedTuple holds only fields like `x: int`; methods are not supported yet",
                help_only("use a `@dataclass` class for a value with methods"),
            )
        if item.value is not None:
            defaulted = item
        elif defaulted is not None:
            raise error_at(
                item,
                Code.INVALID_CLASS_DEFINITION,
                f"field `{field_name(item)}` without a default follows `{field_name(defaulted)}`, "
                "which has one, as CPython rejects",
            )
    return node


def based_on(node: ast.ClassDef, base: str) -> bool:
    return any(named(b, (base,)) for b in node.bases)


def single_base(node: ast.ClassDef, what: str, base: str) -> None:
    if node.keywords or node.decorator_list or len(node.bases) != 1:
        message = f"{what} has the one base `{base}` and no decorator or keyword"
        raise error_at(node, Code.INVALID_CLASS_DEFINITION, message)


@dataclass(frozen=True)
class EnumKind:
    mixin: str
    prints_value: bool


ENUM_KINDS = {
    ("Enum",): EnumKind("", False),
    ("StrEnum",): EnumKind("str", True),
    ("IntEnum",): EnumKind("int", True),
    ("str", "Enum"): EnumKind("str", False),
    ("int", "Enum"): EnumKind("int", False),
}
ENUM_BASES = ("Enum", "StrEnum", "IntEnum")


def is_enum(node: ast.ClassDef) -> bool:
    return any(named(b, ENUM_BASES) for b in node.bases)


def enum_kind(node: ast.ClassDef) -> EnumKind:
    names = tuple(b.id for b in node.bases if isinstance(b, ast.Name))
    if node.keywords or node.decorator_list or len(names) != len(node.bases) or names not in ENUM_KINDS:
        raise error_at(
            node,
            Code.INVALID_CLASS_DEFINITION,
            "an enum has the base `Enum`, `StrEnum`, `IntEnum`, `(str, Enum)` or `(int, Enum)`, and no decorator",
            help_only("CPython takes the data type before `Enum`, as in `class Color(str, Enum):`"),
        )
    return ENUM_KINDS[names]


def enum_numbers(
    node: ast.ClassDef, kind: EnumKind, names: list[str], values: list[int | str | None]
) -> list[int | str]:
    if None not in values:
        return [v for v in values if v is not None]
    if kind.mixin == "str" and not kind.prints_value:
        raise error_at(
            node,
            Code.INVALID_CLASS_DEFINITION,
            "`auto()` in a `(str, Enum)` gives the member's number as a `str`",
            help_only("derive from `StrEnum`, whose `auto()` is the lower case name, or write each value"),
        )
    return [name.lower() if kind.mixin == "str" else i + 1 for i, name in enumerate(names)]


def validate_enum(node: ast.ClassDef) -> Enumeration:
    kind = enum_kind(node)
    named = [enum_member(item, node.name) for item in node.body]
    names = [name for name, _ in named]
    for i, name in enumerate(names):
        if name in names[:i]:
            raise error_at(node.body[i], Code.NAME_CONFLICT, f"`{node.name}` already has a member `{name}`")
    values = [value for _, value in named]
    if None in values and any(v is not None for v in values):
        raise error_at(
            node,
            Code.INVALID_CLASS_DEFINITION,
            "an enum numbers its members with `auto()` only when every member uses it",
            help_only("write `auto()` for every member, or a value for every member"),
        )
    numbered = enum_numbers(node, kind, names, values)
    if len({type(v) for v in numbered}) > 1:
        raise error_at(node, Code.INVALID_CLASS_DEFINITION, "the members of an enum are all `int` or all `str`")
    if kind.mixin and type(numbered[0]).__name__ != kind.mixin:
        message = f"the members of an enum that is also a `{kind.mixin}` are all `{kind.mixin}`"
        raise error_at(node, Code.INVALID_CLASS_DEFINITION, message)
    for i, v in enumerate(numbered):
        if v in numbered[:i]:
            first = names[numbered.index(v)]
            raise error_at(
                node.body[i],
                Code.INVALID_CLASS_DEFINITION,
                f"`{names[i]}` has the value of `{first}`, which CPython makes another name for `{first}`",
                help_only("give each member its own value"),
            )
    return Enumeration(node.name, tuple(names), tuple(numbered), node, kind.mixin, kind.prints_value)


def enum_member(item: ast.stmt, owner: str) -> tuple[str, int | str | None]:
    shape = 'an enum body holds only members such as `RED = 1`, `RED = "red"` or `RED = auto()`'
    if isinstance(item, ast.FunctionDef):
        raise error_at(
            item,
            Code.INVALID_CLASS_DEFINITION,
            "an enum holds no methods yet",
            help_only(f"write a top-level function that takes the member, such as `def {item.name}(m: {owner})`"),
        )
    named = constant(item) if isinstance(item, ast.Assign) else None
    if named is None:
        raise error_at(item, Code.INVALID_CLASS_DEFINITION, shape)
    name, value = named[0], named[1].value
    if name.startswith("_") or name in ("name", "value"):
        raise error_at(item, Code.INVALID_CLASS_DEFINITION, f"`{name}` is not a member name an enum can use")
    if isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id == "auto":
        if value.args or value.keywords:
            raise error_at(value, Code.INVALID_CLASS_DEFINITION, "`auto()` takes no arguments")
        return name, None
    found = value.value if isinstance(value, ast.Constant) else None
    if not isinstance(found, int | str) or isinstance(found, bool):
        raise error_at(value, Code.INVALID_CLASS_DEFINITION, shape)
    return name, found


def base_name(node: ast.ClassDef) -> str:
    name = named_base(node.bases[0])
    assert name is not None
    return name


def validate_exception(node: ast.ClassDef, known: dict[str, str]) -> None:
    if len(node.bases) != 1 or node.keywords or not isinstance(node.bases[0], ast.Name):
        raise error_at(
            node,
            Code.INVALID_CLASS_DEFINITION,
            "an exception class has one base exception, as in `class ParseError(ValueError): pass`",
        )
    base = base_name(node)
    if base not in EXCEPTIONS and base not in known:
        raise error_at(
            node.bases[0],
            Code.INVALID_CLASS_DEFINITION,
            f"`{base}` is neither an exception typethon raises nor a class defined above `{node.name}`",
        )
    if node.decorator_list:
        raise error_at(
            node.decorator_list[0],
            Code.INVALID_CLASS_DEFINITION,
            "an exception class takes no decorator; `@dataclass` is for values",
        )
    if node.name in EXCEPTIONS:
        raise error_at(
            node,
            Code.NAME_CONFLICT,
            f"`{node.name}` is a builtin exception",
            help_only("choose another exception name"),
        )
    extra = [item for item in node.body if not isinstance(item, ast.Pass)]
    if extra:
        raise error_at(
            extra[0],
            Code.INVALID_CLASS_DEFINITION,
            "an exception class holds only `pass`; its message is the argument of `raise`",
        )


def is_constant(e: ast.AST, value: bool | None) -> bool:
    return isinstance(e, ast.Constant) and e.value is value


def is_none(e: ast.AST) -> bool:
    return is_constant(e, None)


def validate_class(node: ast.ClassDef, protocol: bool = False) -> None:
    bases = [b for b in node.bases if generic_params(b) is None]
    if len(bases) > 1 or node.keywords or not all(isinstance(b, ast.Name | ast.Subscript) for b in bases):
        raise error_at(node, Code.INVALID_CLASS_DEFINITION, "a class has one base class, as in `class Square(Shape):`")
    if len(node.decorator_list) > 1:
        raise error_at(
            node.decorator_list[1], Code.INVALID_CLASS_DEFINITION, "a class takes one decorator, `@dataclass`"
        )
    options = class_options(node)
    init = initializer(node)
    if options is not None and options.frozen and init is not None:
        raise error_at(
            init,
            Code.INVALID_CLASS_DEFINITION,
            "a frozen dataclass has no `__init__` of its own, as CPython's frozen `__setattr__` refuses its fields",
            help_only("remove `__init__` and let `@dataclass` write it"),
        )
    declared = any(is_field(item) for item in node.body)
    if declared and not (node.decorator_list or init is not None or bases or protocol):
        raise error_at(
            node,
            Code.INVALID_CLASS_DEFINITION,
            "a class with fields needs `@dataclass` or an `__init__` method, either of which fills them",
        )
    validate_class_body(node, init)


def validate_class_body(node: ast.ClassDef, init: ast.FunctionDef | None) -> None:
    for item in node.body:
        if isinstance(item, ast.Pass):
            continue
        if isinstance(item, ast.FunctionDef):
            compare_own_class(node.name, item)
            validate_method(item)
            validate_post_init(node, item, init)
            continue
        if class_attribute(item) is not None:
            validate_attribute(node, item)
            continue
        if isinstance(item, ast.AnnAssign) and attribute_wrapper(item.annotation) is not None:
            raise error_at(
                item,
                Code.INVALID_CLASS_DEFINITION,
                f"`{attribute_wrapper(item.annotation)}` declares a constant, so it needs a value",
            )
        if not is_field(item):
            raise error_at(item, Code.INVALID_CLASS_DEFINITION, BODY_SHAPE)
        if (init is not None or not node.decorator_list) and item.value is not None:
            raise error_at(
                item,
                Code.INVALID_CLASS_DEFINITION,
                "a value in the class body is shared by every object",
                help_only(
                    f"assign `self.{field_name(item)}` in `__init__`, or write "
                    f"`{field_name(item)}: ClassVar[{tree_text(item.annotation)}] = ...` for a constant"
                ),
            )
        field_info(item)


def validate_post_init(node: ast.ClassDef, item: ast.FunctionDef, init: ast.FunctionDef | None) -> None:
    if item.name != "__post_init__":
        return
    if not node.decorator_list or init is not None:
        raise error_at(
            item,
            Code.INVALID_CLASS_DEFINITION,
            "`__post_init__` runs at the end of the `__init__` that `@dataclass` writes",
            help_only("add `@dataclass` and remove `__init__`, or call the method from `__init__`"),
        )
    if len(item.args.args) > 1 or item.args.kwonlyargs or item.args.vararg:
        raise error_at(item, Code.INVALID_CLASS_DEFINITION, "`__post_init__` takes only `self`")


BODY_SHAPE = (
    "a class body holds field annotations like `x: int`, methods and constants like `LIMIT = 3` "
    "or `LIMIT: ClassVar[int] = 3`"
)


def validate_attribute(node: ast.ClassDef, item: ast.stmt) -> None:
    if isinstance(item, ast.AnnAssign) and node.decorator_list and attribute_wrapper(item.annotation) == "Final":
        raise error_at(
            item,
            Code.INVALID_CLASS_DEFINITION,
            "in a `@dataclass`, a `Final` annotation makes a field with a default, as CPython does",
            help_only(f"write `{field_name(item)}: ClassVar[...] = ...` for a class constant"),
        )


INIT_RETURNS = "`__init__` returns None, as CPython requires"


def initializer(node: ast.ClassDef) -> ast.FunctionDef | None:
    return next((i for i in node.body if isinstance(i, ast.FunctionDef) and i.name == "__init__"), None)


def validate_initializer(node: ast.FunctionDef) -> None:
    if node.decorator_list:
        raise error_at(node.decorator_list[0], Code.INVALID_CLASS_DEFINITION, "`__init__` takes no decorator")
    if node.returns is not None and not is_none(node.returns):
        raise error_at(node.returns, Code.INVALID_RETURN_TYPE, INIT_RETURNS)


def is_field(item: ast.stmt) -> TypeGuard[ast.AnnAssign]:
    return (
        isinstance(item, ast.AnnAssign)
        and isinstance(item.target, ast.Name)
        and attribute_wrapper(item.annotation) is None
    )


ATTRIBUTE_WRAPPERS = ("ClassVar", "Final")


def attribute_wrapper(annotation: ast.expr) -> str | None:
    head = annotation.value if isinstance(annotation, ast.Subscript) else annotation
    return head.id if isinstance(head, ast.Name) and head.id in ATTRIBUTE_WRAPPERS else None


def class_attribute(item: ast.stmt) -> tuple[str, Constant] | None:
    found = constant(item)
    if found is None or not isinstance(item, ast.AnnAssign):
        return found
    if attribute_wrapper(item.annotation) is None:
        return None
    declared = item.annotation.slice if isinstance(item.annotation, ast.Subscript) else None
    return found[0], Constant(found[1].value, declared)


def attributes_of(node: ast.ClassDef) -> list[tuple[int, ast.stmt, str, Constant]]:
    found = [(i, item, class_attribute(item)) for i, item in enumerate(node.body)]
    return [(i, item, *named) for i, item, named in found if named is not None]


METHOD_DECORATORS = ("staticmethod", "classmethod", "property")
CONTEXT_METHODS = ("__enter__", "__exit__", "__aenter__", "__aexit__")


def is_context_manager(node: ast.FunctionDef) -> bool:
    return len(node.decorator_list) == 1 and named(node.decorator_list[0], ("contextmanager",))


FIRST_PARAMETERS = {None: "self", "classmethod": "cls", "property": "self"}


def method_decorator(node: ast.FunctionDef) -> str | None:
    if not node.decorator_list:
        return None
    deco = node.decorator_list[0]
    if len(node.decorator_list) > 1 or not named(deco, METHOD_DECORATORS):
        raise error_at(
            deco,
            Code.INVALID_CLASS_DEFINITION,
            "a method takes one decorator, `@staticmethod`, `@classmethod` or `@property`",
        )
    return deco.id


def merge_positional_only(node: ast.FunctionDef) -> None:
    args = node.args
    for arg in args.posonlyargs:
        vars(arg)["positional_only"] = True
    args.args = [*args.posonlyargs, *args.args]
    args.posonlyargs = []


def validate_method(node: ast.FunctionDef) -> None:
    merge_positional_only(node)
    if node.name == "__init__":
        validate_initializer(node)
    elif node.name in SPECIAL:
        validate_special(node)
    elif node.name[:2] == node.name[-2:] == "__" and node.name not in (*CONTEXT_METHODS, "__post_init__"):
        raise error_at(node, Code.UNSUPPORTED_SYNTAX, f"special method `{node.name}` is not supported")
    kind = method_decorator(node)
    validate_async_method(node, kind)
    args = node.args.args
    first = FIRST_PARAMETERS.get(kind)
    if first is not None and (not args or args[0].arg != first):
        raise error_at(
            node, Code.INVALID_CLASS_DEFINITION, f"method `{node.name}` needs `{first}` as its first parameter"
        )
    if kind == "property" and len(args) > 1:
        raise error_at(args[1], Code.INVALID_CLASS_DEFINITION, f"property `{node.name}` takes only `self`")
    validate_function(node, receiver=first is not None)


def tests_class(e: ast.AST, param: str, cls: str) -> bool:
    if not (isinstance(e, ast.Call) and named(e.func, ("isinstance",)) and len(e.args) == 2):
        return False
    return named(e.args[0], (param,)) and named(e.args[1], (cls,))


def compare_own_class(cls: str, node: ast.FunctionDef) -> None:
    params = node.args.args
    if node.name != "__eq__" or len(params) != 2 or not named(params[1].annotation, ("object",)):
        return
    first, param = node.body[0], params[1].arg
    guards = isinstance(first, ast.If) and isinstance(first.test, ast.UnaryOp) and isinstance(first.test.op, ast.Not)
    if guards and len(node.body) > 1 and tests_class(first.test.operand, param, cls) and not first.orelse:
        node.body.pop(0)
    elif isinstance(first, ast.Return) and isinstance(first.value, ast.BoolOp) and isinstance(first.value.op, ast.And):
        if tests_class(first.value.values[0], param, cls):
            rest = first.value.values[1:]
            first.value = rest[0] if len(rest) == 1 else placed(ast.BoolOp(ast.And(), rest), first.value)
            guards = True
    if not guards:
        raise error_at(
            node,
            Code.INVALID_CLASS_DEFINITION,
            f"`__eq__` compares objects of `{cls}`, so it starts by testing the class of `{param}`",
            help_only(f"start with `if not isinstance({param}, {cls}): return NotImplemented`"),
        )
    params[1].annotation = placed(ast.Constant(cls), node)


def validate_special(node: ast.FunctionDef) -> None:
    if node.decorator_list:
        raise error_at(node.decorator_list[0], Code.INVALID_CLASS_DEFINITION, f"`{node.name}` takes no decorator")
    params = SPECIAL[node.name].params
    args = node.args
    given = len(args.args) - 1
    if params is not None and (given != params or args.defaults or args.vararg or args.kwonlyargs):
        what = "only `self`" if params == 0 else "`self` and one other parameter"
        raise error_at(node, Code.INVALID_CLASS_DEFINITION, f"`{node.name}` takes {what}, as CPython calls it")


ASYNC_METHODS = {
    "__init__": "it builds its object before anything can wait",
    "property": "a property is read, not awaited",
}


def validate_async_method(node: ast.FunctionDef, kind: str | None) -> None:
    reason = ASYNC_METHODS.get("property" if kind == "property" else node.name)
    if is_coroutine(node) and reason is not None:
        raise error_at(node, Code.INVALID_ASYNC, f"`{node.name}` cannot be `async`: {reason}")


def validate_function(node: ast.FunctionDef, receiver: bool = False) -> None:
    merge_positional_only(node)
    args = node.args
    if args.kwarg:
        raise error_at(args.kwarg, Code.UNSUPPORTED_SYNTAX, "`**kwargs` is not supported")
    if node.returns is None:
        raise error_at(
            node, Code.MISSING_ANNOTATION, f"function `{node.name}` needs a return annotation like `-> None`"
        )
    seen: set[str] = set()
    for i, arg in enumerate([*args.args, *([args.vararg] if args.vararg else []), *args.kwonlyargs]):
        if arg.arg in seen:
            raise error_at(arg, Code.INVALID_SYNTAX, f"duplicate argument '{arg.arg}' in function definition")
        seen.add(arg.arg)
        if arg.annotation is None and not (receiver and i == 0):
            raise error_at(arg, Code.MISSING_ANNOTATION, f"parameter `{arg.arg}` needs a type annotation")
    for bound in [n for f in ast.walk(node) if isinstance(f, ast.Lambda) for n in ast.walk(f.body)]:
        if isinstance(bound, ast.NamedExpr):
            raise error_at(
                bound, Code.UNSUPPORTED_SYNTAX, "`:=` is not supported inside a lambda", help_only("write a `def`")
            )
