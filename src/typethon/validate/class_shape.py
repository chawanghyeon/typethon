import ast
from collections.abc import Collection, Container, Sequence
from dataclasses import dataclass
from typing import TypeGuard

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
    replaced,
    span_of,
    written_after,
)
from typethon.diagnostics.private_names import private_name
from typethon.middle.contracts import DESCRIBE, around, missing_param, type_advice
from typethon.middle.exceptions import Exceptions
from typethon.middle.program import ClassTools, Enumeration
from typethon.middle.special import SPECIAL, UPDATING, Special
from typethon.middle.types import GROUPS, show
from typethon.syntax.annotation_parts import generic_name, generic_params, named_base, union_parts
from typethon.syntax.astutil import is_coroutine, placed, source_text, tree_text, write_as
from typethon.syntax.calls import called_name
from typethon.syntax.declarations import field_name
from typethon.syntax.expressions import is_ellipsis, is_none, named, string_literal
from typethon.syntax.loose_types import loose_annotation
from typethon.syntax.names import stored_attributes
from typethon.syntax.new_nodes import loaded
from typethon.syntax.scopes import own_parameters
from typethon.syntax.statements import assigned_name, written_doc
from typethon.syntax.walk import walk
from typethon.validate.dataclass_shape import class_options, field_info
from typethon.validate.own_class import compare_own_class
from typethon.validate.special_methods import EXITS, refused_method, validate_exit


@dataclass
class Constant:
    value: ast.expr
    annotation: ast.expr | None


def methods_of(classes: list[ast.ClassDef]) -> list[ast.FunctionDef]:
    return [item for c in classes for item in c.body if isinstance(item, ast.FunctionDef)]


def members(cls: ast.ClassDef | ast.Module) -> dict[str, ast.FunctionDef]:
    return {item.name: item for item in cls.body if isinstance(item, ast.FunctionDef)}


def constant(node: ast.AST) -> tuple[str, Constant] | None:
    if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
        return node.targets[0].id, Constant(node.value, None)
    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.value is not None:
        return node.target.id, Constant(node.value, final_type(node.annotation))
    return None


def write_classes_alike(tree: ast.Module) -> None:
    classes = [n for n in walk(tree) if isinstance(n, ast.ClassDef)]
    for node in classes:
        for i, item in enumerate(node.body):
            if isinstance(item, ast.Expr) and is_ellipsis(item.value):
                node.body[i] = placed(ast.Pass(), item)
    if any(c.name == "object" for c in classes):
        return
    for node in classes:
        if node.bases and named(node.bases[-1], ("object",)) and not node.keywords:
            node.bases.pop()


def changes_self(method: ast.FunctionDef) -> None:
    receiver = method.args.args[0] if method.args.args else None
    if receiver is not None and receiver.annotation is None:
        parts = [loaded(name, receiver) for name in ("inout", "Self")]
        for part in parts:
            write_as(part, loaded(receiver.arg, receiver))
        receiver.annotation = placed(ast.Subscript(parts[0], parts[1], ast.Load()), receiver)


def type_annotations(tree: ast.AST) -> list[ast.expr]:
    nodes = list(walk(tree))
    notes = [n.annotation for n in nodes if isinstance(n, ast.arg | ast.AnnAssign)]
    notes += [n.returns for n in nodes if isinstance(n, ast.FunctionDef)]
    return [note for note in notes if note is not None]


TYPE_FORMS = (
    "list",
    "dict",
    "set",
    "frozenset",
    "tuple",
    "Optional",
    "Union",
    "Literal",
    "Annotated",
    "Callable",
    "Awaitable",
    "Coroutine",
    "Sequence",
    "Iterable",
    "Iterator",
    "AsyncIterator",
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
        return value.id in known or value.id == "Any"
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


def class_tools(node: ast.ClassDef) -> ClassTools:
    tools = vars(node).get("class_tools")
    return tools if isinstance(tools, ClassTools) else ClassTools()


def lifts_methods(node: ast.ClassDef) -> bool:
    return class_tools(node) != ClassTools()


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
                "a NamedTuple holds only fields like `x: int` and methods",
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


def class_parts(node: ast.ClassDef) -> tuple[list[ast.Assign], list[ast.FunctionDef], list[ast.stmt]]:
    members = [item for item in node.body if isinstance(item, ast.Assign) and assigned_name(item) is not None]
    methods = methods_of([node])
    return members, methods, [item for item in node.body if item not in members and item not in methods]


def plain_enum_kind(node: ast.ClassDef) -> EnumKind | None:
    names = tuple(b.id for b in node.bases if isinstance(b, ast.Name))
    plain = not node.keywords and all(named(d, ("unique",)) for d in node.decorator_list)
    return ENUM_KINDS.get(names) if plain and len(names) == len(node.bases) else None


def enum_kind(node: ast.ClassDef) -> EnumKind:
    kind = plain_enum_kind(node)
    if kind is None:
        raise error_at(
            node,
            Code.INVALID_CLASS_DEFINITION,
            "an enum has the base `Enum`, `StrEnum`, `IntEnum`, `(str, Enum)` or `(int, Enum)`, and no decorator "
            "but `@unique`",
            help_only("CPython takes the data type before `Enum`, as in `class Color(str, Enum):`"),
        )
    return kind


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


def distinct_members(names: list[str], values: Sequence[object], at: Sequence[ast.stmt]) -> None:
    for i, v in enumerate(values):
        if v in values[:i] and names[i] not in names[:i]:
            first = names[values.index(v)]
            raise error_at(
                at[i],
                Code.INVALID_CLASS_DEFINITION,
                f"`{names[i]}` has the value of `{first}`, which CPython makes another name for `{first}`",
                help_only("give each member its own value"),
            )


def validate_enum(node: ast.ClassDef) -> Enumeration:
    kind = enum_kind(node)
    node.decorator_list = []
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
    distinct_members(names, numbered, node.body)
    return Enumeration(
        node.name,
        tuple(names),
        tuple(numbered),
        node,
        kind.mixin,
        kind.prints_value,
        class_tools(node),
        written_doc(node),
    )


def enum_member(item: ast.stmt, owner: str) -> tuple[str, int | str | None]:
    shape = 'an enum body holds only members such as `RED = 1`, `RED = "red"` or `RED = auto()`'
    if isinstance(item, ast.FunctionDef):
        raise error_at(
            item,
            Code.INVALID_CLASS_DEFINITION,
            "an enum with methods holds only members and methods, so this statement is not read here",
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


HELD = "keep a `{0}` in a field, with a method for each thing the program does with it"
MIXED = f"{HELD}, or extend `{{1}}` of `collections.abc`, which writes most of them"
VALUED = "keep the `{0}` in a field of a `@dataclass(frozen=True)`, or give it a name with `NewType`"
BUILTIN_BASES = {
    "dict": MIXED.format("dict", "MutableMapping[K, V]"),
    "list": MIXED.format("list", "MutableSequence[T]"),
    "set": MIXED.format("set", "MutableSet[T]"),
    "frozenset": MIXED.format("frozenset", "Set[T]"),
    "tuple": "extend `NamedTuple` and write the items as fields",
    "type": "a class made by a metaclass is written out, or made by a function that returns an object",
    **{name: VALUED.format(name) for name in ("str", "bytes", "int", "float", "bool", "complex")},
}


def refuse_builtin_base(node: ast.ClassDef) -> None:
    for base in node.bases:
        name = named_base(base)
        if name in BUILTIN_BASES:
            raise error_at(
                base,
                Code.INVALID_CLASS_DEFINITION,
                f"a class cannot extend `{name}`, a builtin type whose methods are compiled in place",
                help_only(BUILTIN_BASES[name]),
            )


def validate_exception_base(node: ast.ClassDef, base: ast.expr, known: Exceptions) -> None:
    if not isinstance(base, ast.Name):
        raise error_at(
            base,
            Code.INVALID_CLASS_DEFINITION,
            f"an exception class names each exception it extends, as in `class {node.name}(ValueError)`",
            help_only(
                f"extend an exception of Python, and raise `{source_text(base)}` itself where its caller needs it"
            )
            if isinstance(base, ast.Attribute)
            else None,
        )
    if not known.holds(base.id):
        raise error_at(
            base,
            Code.INVALID_CLASS_DEFINITION,
            f"`{base.id}` is neither a class defined above `{node.name}` nor an exception of typethon"
            if len(node.bases) == 1
            else f"`{base.id}` is no exception defined above `{node.name}`, and every base of one is an exception",
        )
    if base.id in GROUPS:
        raise error_at(
            base,
            Code.INVALID_CLASS_DEFINITION,
            f"`{base.id}` cannot be a base class, as CPython builds each part of a split group through `derive`",
            help_only("raise an `ExceptionGroup`, and put the data in a class of one of its exceptions"),
        )


def validate_exception(node: ast.ClassDef, known: Exceptions) -> None:
    refuse_builtin_base(node)
    for base in node.bases:
        validate_exception_base(node, base, known)
    if node.decorator_list:
        raise error_at(
            node.decorator_list[0],
            Code.INVALID_CLASS_DEFINITION,
            "an exception class takes no decorator; `@dataclass` is for values",
        )
    if node.name in known.known:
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


def class_bases(node: ast.ClassDef) -> list[str]:
    return [name for b in node.bases if (name := named_base(b)) is not None]


def merged_order(sequences: list[list[str]]) -> list[str] | None:
    order: list[str] = []
    pending = [s for s in sequences if s]
    while pending:
        head = next((s[0] for s in pending if all(s[0] not in t[1:] for t in pending)), None)
        if head is None:
            return None
        order.append(head)
        pending = [t for t in (s[1:] if s[0] == head else s for s in pending) if t]
    return order


def linear_order(node: ast.ClassDef, known: dict[str, ast.ClassDef]) -> list[ast.ClassDef]:
    orders: dict[str, list[str]] = {}

    def order_of(cls: ast.ClassDef) -> list[str]:
        if cls.name not in orders:
            parents = [known[b] for b in class_bases(cls) if b in known and b != cls.name]
            merged = merged_order([*(order_of(p) for p in parents), [p.name for p in parents]])
            if merged is None:
                raise error_at(
                    cls,
                    Code.INVALID_CLASS_DEFINITION,
                    f"the bases `{', '.join(p.name for p in parents)}` of `{cls.name}` have no consistent method "
                    "resolution order, as CPython refuses",
                    help_only("list a class before the classes it extends"),
                )
            orders[cls.name] = [cls.name, *merged]
        return orders[cls.name]

    return [known[name] for name in order_of(node)[1:]]


def refuse_class_arguments(node: ast.ClassDef) -> None:
    if not node.keywords:
        return
    given = node.keywords[0]
    metaclass = given.arg == "metaclass"
    raise error_at(
        given.value,
        Code.INVALID_CLASS_DEFINITION,
        "typethon has no metaclasses" if metaclass else f"`class {node.name}` takes base classes only",
        help_only("write what it does as a function that takes the object, or as a method of a base class")
        if metaclass
        else help_only(f"take `{given.arg}=` out, and give the value as a constant of the class"),
    )


def refuse_misspelt_initializer(node: ast.ClassDef, protocol: bool) -> None:
    if protocol or node.bases or node.decorator_list or initializer(node) is not None:
        return
    for name, method in members(node).items():
        sets = set_through_receiver(method) - set(members(node))
        if name[:1] == name[-1:] == "_" and name.strip("_") == "init" and sets and not is_coroutine(method):
            at = span_of(method)
            begin = at.col + len("def ")
            edit = Edit(Span(at.line, begin, at.line, begin + len(name), at.file), "__init__")
            raise error_at(
                method,
                Code.INVALID_CLASS_DEFINITION,
                f"Python calls `__init__` to fill the fields of a new object, and `{node.name}` has only `{name}`",
                Fix("name it `__init__`", Applicability.UNSAFE, (edit,)),
            )


def validate_class(node: ast.ClassDef, protocol: bool, params: tuple[str, ...], mentioned: Collection[str]) -> None:
    bases = [b for b in node.bases if generic_params(b) is None]
    if not all(isinstance(b, ast.Name | ast.Subscript) for b in bases):
        raise error_at(node, Code.INVALID_CLASS_DEFINITION, "a class has base classes, as in `class Square(Shape):`")
    if len(bases) > 1 and not all(isinstance(b, ast.Name) for b in bases):
        raise error_at(
            node,
            Code.INVALID_CLASS_DEFINITION,
            "a class with several bases extends classes by name, and no generic class yet",
        )
    if len(node.decorator_list) > 1:
        raise error_at(
            node.decorator_list[1], Code.INVALID_CLASS_DEFINITION, "a class takes one decorator, `@dataclass`"
        )
    options = class_options(node)
    refuse_misspelt_initializer(node, protocol)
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
    validate_class_body(node, init, params, mentioned)


def slots_item(item: ast.stmt) -> ast.Assign | None:
    if isinstance(item, ast.Assign) and len(item.targets) == 1 and named(item.targets[0], ("__slots__",)):
        return item
    return None


def validate_mixins(node: ast.ClassDef, known: set[str]) -> None:
    for extra in node.bases[1:]:
        if not named(extra, known):
            raise error_at(
                extra,
                Code.INVALID_CLASS_DEFINITION,
                f"`{source_text(extra)}` is not a plain class defined above `{node.name}`; a class with several "
                "bases extends classes of the program, none of them generic",
            )


def field_names(cls: ast.ClassDef) -> set[str]:
    return {field_name(item) for item in cls.body if is_field(item)}


def stores_through(method: ast.FunctionDef) -> list[ast.Attribute]:
    receiver = method.args.args[0].arg
    return [n for n in stored_attributes(method) if named(n.value, (receiver,))]


def set_through_receiver(method: ast.FunctionDef) -> set[str]:
    if method_decorator(method) == "staticmethod" or not method.args.args:
        return set()
    return {n.attr for n in stores_through(method)}


SLOTS_KNOWN = "remove it: an object of typethon has only the fields its class sets"


def slots_fix(node: ast.ClassDef, item: ast.Assign, mentioned: Collection[str]) -> Fix:
    if "__slots__" in mentioned:
        return help_only("write the names where `__slots__` is read, and then take it out")
    gone = deleted_lines(item) if len(node.body) > 1 else replaced(item, "pass")
    return Fix(SLOTS_KNOWN, Applicability.SAFE, (gone,))


def validate_slots(node: ast.ClassDef, item: ast.Assign, mentioned: Collection[str]) -> None:
    parts = item.value.elts if isinstance(item.value, ast.Tuple | ast.List) else [item.value]
    names = {None if (text := string_literal(p)) is None else private_name(text, node.name) for p in parts}
    if None in names:
        raise error_at(
            item,
            Code.INVALID_CLASS_DEFINITION,
            '`__slots__` lists the attribute names as strings, as in `__slots__ = ("x", "y")`',
        )
    if class_bases(node):
        raise error_at(
            item,
            Code.INVALID_CLASS_DEFINITION,
            "`__slots__` in a class with a base class is not supported yet",
            slots_fix(node, item, mentioned),
        )
    stored = field_names(node)
    for method in methods_of([node]):
        stored |= set_through_receiver(method)
    missing = sorted(stored - {n for n in names if n is not None})
    if missing:
        raise error_at(
            item,
            Code.INVALID_CLASS_DEFINITION,
            f"`{missing[0]}` is set on a `{node.name}` but is not in `__slots__`, where CPython raises AttributeError",
            help_only(f'add "{missing[0]}" to `__slots__`'),
        )


def field_without_final(ann: ast.expr) -> Fix | None:
    if attribute_wrapper(ann) != "Final" or not isinstance(ann, ast.Subscript):
        return None
    text = source_text(ann.slice)
    return Fix(f"write `{text}` for a field that `__init__` sets", Applicability.UNSAFE, (replaced(ann, text),))


def validate_class_item(
    node: ast.ClassDef, item: ast.stmt, init: ast.FunctionDef | None, mentioned: Collection[str]
) -> None:
    if isinstance(item, ast.Pass):
        return
    slots = slots_item(item)
    if slots is not None:
        validate_slots(node, slots, mentioned)
        return
    if isinstance(item, ast.FunctionDef):
        validate_method(item, len(node.body) == 1 or item.name in mentioned)
        validate_post_init(node, item, init)
        return
    if class_attribute(item) is not None:
        validate_attribute(node, item)
        return
    if isinstance(item, ast.AnnAssign) and attribute_wrapper(item.annotation) is not None:
        raise error_at(
            item,
            Code.INVALID_CLASS_DEFINITION,
            f"`{attribute_wrapper(item.annotation)}` declares a constant, so it needs a value",
            field_without_final(item.annotation),
        )
    if isinstance(item, ast.Delete):
        seen = len(node.body) == 1 or any(not isinstance(t, ast.Name) or t.id in mentioned for t in item.targets)
        keep = help_only("take it out, and write the value itself where the class body reads the name")
        dropped = keep if seen else Fix("take it out", Applicability.UNSAFE, (deleted_lines(item),))
        raise error_at(item, Code.INVALID_CLASS_DEFINITION, "`del` in a class body is not supported", dropped)
    if not is_field(item):
        raise error_at(item, Code.INVALID_CLASS_DEFINITION, BODY_SHAPE)
    if (init is not None or not node.decorator_list) and item.value is not None:
        raise error_at(
            item,
            Code.INVALID_CLASS_DEFINITION,
            "a value in the class body is shared by every object",
            Fix(
                f"write `{field_name(item)}: ClassVar[{tree_text(item.annotation)}] = ...` for a constant, or assign "
                f"`self.{field_name(item)}` in `__init__`",
                Applicability.UNSAFE,
                around(item.annotation, "ClassVar"),
                (("typing", "ClassVar"),),
            ),
        )
    field_info(item)


def validate_class_body(
    node: ast.ClassDef, init: ast.FunctionDef | None, params: tuple[str, ...] = (), mentioned: Collection[str] = ()
) -> None:
    failed: list[CompileError] = []
    for item in node.body:
        try:
            if isinstance(item, ast.FunctionDef):
                compare_own_class(node.name, params, item)
            validate_class_item(node, item, init, mentioned)
        except CompileError as e:
            failed.append(e)
    if failed:
        raise CompileError(*(d for e in failed for d in e.diagnostics), files=[f for e in failed for f in e.files])
    if any(slots_item(item) is not None for item in node.body):
        node.body = [item for item in node.body if slots_item(item) is None] or [placed(ast.Pass(), node)]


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
    if len(item.args.args) > 1 or item.args.kwonlyargs or item.args.vararg or item.args.kwarg:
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


def names_dataclass(decorator: ast.expr) -> bool:
    return named(decorator, ("dataclass",)) or called_name(decorator) == "dataclass"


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
CANCELLED_EXIT, RAISED_EXIT = "__aexit_cancelled__", "__aexit_raised__"
CONTEXT_METHODS = ("__enter__", "__aenter__", *EXITS, CANCELLED_EXIT, RAISED_EXIT)
MATCHED = "__match_args__"
KNOWN_METHODS = (*CONTEXT_METHODS, "__post_init__", "__aiter__", "__anext__", MATCHED)


def is_context_manager(node: ast.FunctionDef) -> bool:
    return len(node.decorator_list) == 1 and named(node.decorator_list[0], ("contextmanager",))


def is_async_context_manager(node: ast.FunctionDef) -> bool:
    return len(node.decorator_list) == 1 and named(node.decorator_list[0], ("asynccontextmanager",))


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


def validate_method(node: ast.FunctionDef, kept: bool) -> None:
    merge_positional_only(node)
    if node.name == "__init__":
        validate_initializer(node)
    elif node.name in SPECIAL:
        validate_special(node)
    elif node.name in EXITS:
        validate_exit(node)
    elif node.name[:2] == node.name[-2:] == "__" and node.name not in KNOWN_METHODS:
        raise refused_method(node, kept)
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
    validate_function(node, first is not None, SPECIAL.get(node.name, WRITTEN).takes is None)


def validate_special(node: ast.FunctionDef) -> None:
    if node.decorator_list:
        raise error_at(node.decorator_list[0], Code.INVALID_CLASS_DEFINITION, f"`{node.name}` takes no decorator")
    params = SPECIAL[node.name].params
    args = node.args
    given = len(args.args) - 1
    if params is not None and (given != params or args.defaults or args.vararg or args.kwarg or args.kwonlyargs):
        what = "only `self`" if params == 0 else "`self` and one other parameter"
        raise error_at(node, Code.INVALID_CLASS_DEFINITION, f"`{node.name}` takes {what}, as CPython calls it")


ASYNC_METHODS = {
    "__init__": "it builds its object before anything can wait",
    "property": "a property is read, not awaited",
    **dict.fromkeys(UPDATING.values(), "an augmented assignment does not await"),
}


def validate_async_method(node: ast.FunctionDef, kind: str | None) -> None:
    reason = ASYNC_METHODS.get("property" if kind == "property" else node.name)
    if is_coroutine(node) and reason is not None:
        raise error_at(node, Code.INVALID_ASYNC, f"`{node.name}` cannot be `async`: {reason}")


WRITTEN = Special(None, None)


def only_type(node: ast.FunctionDef, arg: ast.arg) -> Fix | None:
    taken = SPECIAL[node.name].takes if node.name in SPECIAL else None
    if taken is None:
        return None
    text = f"{arg.arg}: {show(taken)}"
    return Fix(f"write `{text}`", Applicability.SAFE, (written_after(arg, text.removeprefix(arg.arg)),))


def untyped(node: ast.FunctionDef, arg: ast.arg, receiver: bool) -> CompileError:
    stars = "*" if arg is node.args.vararg else "**" if arg is node.args.kwarg else ""
    advice = type_advice(f"{stars}{arg.arg}") + (", the type of each value it takes" if stars else "")
    written = None if loose_annotation(arg) is None else help_only(DESCRIBE)
    return missing_param(arg, written or (only_type(node, arg) if receiver else None) or help_only(advice))


def validate_function(node: ast.FunctionDef, receiver: bool = False, inferring: bool = True) -> None:
    merge_positional_only(node)
    seen: set[str] = set()
    for i, arg in enumerate(own_parameters(node.args)):
        if arg.arg in seen:
            raise error_at(arg, Code.INVALID_SYNTAX, f"duplicate argument '{arg.arg}' in function definition")
        seen.add(arg.arg)
        if arg.annotation is None and not (receiver and i == 0) and not inferring:
            raise untyped(node, arg, receiver)
    for bound in [n for f in walk(node) if isinstance(f, ast.Lambda) for n in walk(f.body)]:
        if isinstance(bound, ast.NamedExpr):
            raise error_at(
                bound, Code.UNSUPPORTED_SYNTAX, "`:=` is not supported inside a lambda", help_only("write a `def`")
            )
