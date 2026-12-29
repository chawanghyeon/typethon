import ast
from collections.abc import Callable
from dataclasses import replace

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, CompileError, Fix, error_at, help_only, replaced
from typethon.middle.callables import callable_of, future_of_call
from typethon.middle.contracts import DESCRIBE
from typethon.middle.function_names import UNKNOWN
from typethon.middle.near_names import near_fix, written_names
from typethon.middle.program import Func
from typethon.middle.types import (
    BOOL,
    BYTES,
    EXCEPTION,
    FLOAT,
    INT,
    JSON_CONTAINERS,
    JSON_VALUE,
    JSONV,
    LOST,
    NEVER,
    NONE,
    PRIMS,
    STR,
    BoxFnT,
    ClassT,
    DictT,
    DynT,
    EitherT,
    EnumT,
    FnT,
    FrozenSetT,
    ListT,
    LitT,
    Mode,
    NamedT,
    NewT,
    OpaqueT,
    OptT,
    Prim,
    TupleT,
    Type,
    UnionT,
    VarTupleT,
    dict_type,
    diverges,
    frozenset_type,
    joined_literal,
    json_shaped,
    members_of,
    present,
    refined_slot,
    set_type,
    show,
    union_of,
    wrapped_by,
)
from typethon.resolve.consteval import fold
from typethon.resolve.resolve import inline_value
from typethon.syntax.annotation_parts import (
    GIVEN,
    TOLD_BY,
    WRITTEN_TYPE,
    annotated_parts,
    awaited_part,
    generic_name,
    subscripts,
    union_parts,
    unquoted,
)
from typethon.syntax.astutil import parsed_at, source_text, tree_text
from typethon.syntax.contracts import BORROW, CONTRACTS, contract_of
from typethon.syntax.declarations import field_name
from typethon.syntax.expressions import display_items, dotted_name, int_literal, is_ellipsis, is_none, named
from typethon.syntax.loose_types import CONTAINERS, loose_annotation
from typethon.syntax.rebinding import is_written
from typethon.syntax.scopes import NameMap
from typethon.syntax.walk import copied, walk
from typethon.typeck.lineage import class_type
from typethon.typeck.open_objects import package_type
from typethon.typeck.state import FnCtxt
from typethon.validate.builtin_names import undefined
from typethon.validate.class_shape import final_type, is_field
from typethon.validate.constant_shape import is_frozen_call, validate_constant_shape
from typethon.validate.imports import NO_RETURN, UNTYPED, misplaced_no_return, untyped_error
from typethon.validate.type_names import BY_INDEX

CONTRACT_PLACE = ("the whole type of a parameter", "the whole result of a function")
PINNED = "an iterator stays in the variable or loop its generator call made, so it never moves once it has started"
ITERATORS = {"Iterator": "a generator function", "AsyncIterator": "an async generator function"}
EXACT_WHOLE = 2**53
READ_WHOLE = ast.Name | ast.Attribute | ast.Call | ast.Subscript
CONCRETE = {"Mapping": "dict", "Sequence": "list", "Iterable": "list"}


def written_type(cx: FnCtxt, text: str, at: ast.expr) -> Type:
    return resolve(cx, vars(at).get(WRITTEN_TYPE) or parsed_at(text, at), allow_none=True)


def signed_literal(e: ast.expr) -> int | None:
    if isinstance(e, ast.UnaryOp) and isinstance(e.op, ast.USub):
        whole = int_literal(e.operand)
        return None if whole is None else -whole
    return int_literal(e)


def narrowed_fix(node: ast.expr, how: str) -> Fix:
    text = source_text(node)
    text = how.format(text if isinstance(node, READ_WHOLE) or "({})" in how else f"({text})")
    return Fix(f"convert it: `{text}`", Applicability.UNSAFE, (replaced(node, text),))


def each_checked(node: ast.expr, got: Type, wanted: Type) -> Fix | None:
    if type(got) is not type(wanted) or got not in (ListT(JSONV), DictT(STR, JSONV)) or not json_shaped(wanted, ()):
        return None
    text = source_text(node)
    whole = isinstance(node, READ_WHOLE)
    pairs = f"{text}.items()" if whole else f"({text}).items()"
    copied = f"[item for item in {text}]" if type(got) is ListT else f"{{key: value for key, value in {pairs}}}"
    return Fix(f"check each item: `{copied}`", Applicability.UNSAFE, (replaced(node, copied),))


def converted_fix(node: ast.AST, got: Type, wanted: Type) -> Fix | None:
    target = present(wanted)
    if not isinstance(node, ast.expr) or target is None:
        return None
    checked = each_checked(node, got, target)
    if checked is not None:
        return checked
    if isinstance(got, OpaqueT) and target in got.rules.narrowed:
        return narrowed_fix(node, got.rules.narrowed[target])
    if isinstance(got, ClassT) and got.rules.reads_as and target == BYTES:
        return narrowed_fix(node, "bytes({})")
    if target != FLOAT or got == FLOAT or not {*members_of(got)} <= {INT, FLOAT}:
        return None
    whole = signed_literal(node)
    exact = whole is not None and abs(whole) <= EXACT_WHOLE
    text = f"{whole}.0" if exact else f"float({source_text(node)})"
    return Fix(f"make it a float: `{text}`", Applicability.UNSAFE, (replaced(node, text),))


def unassignable(node: ast.AST, got: Type, wanted: Type, place: str) -> CompileError:
    message = f"cannot assign {show(got)} to {place} of type {show(wanted)}"
    return error_at(node, Code.INVALID_ASSIGNMENT, message, converted_fix(node, got, wanted))


def wrong_count(node: ast.AST, t: Type, targets: int) -> CompileError:
    return error_at(node, Code.INVALID_ASSIGNMENT, f"cannot unpack {show(t)} into {targets} targets")


def mismatch(node: ast.AST, got: Type, name: str, declared: Type) -> CompileError:
    return unassignable(node, got, declared, f"`{name}`")


def pair(node: ast.Subscript, message: str) -> list[ast.expr]:
    if not (isinstance(node.slice, ast.Tuple) and len(node.slice.elts) == 2):
        raise error_at(node, Code.INVALID_TYPE_FORM, message)
    return node.slice.elts


def literal_type(name: str, values: tuple[str | int, ...]) -> Type:
    return BOOL if name == "bool" and len(values) > 1 else LitT(name, values)


def literal_values(node: ast.Subscript) -> tuple[dict[str, list[str | int]], bool]:
    held: dict[str, list[str | int]] = {}
    none = False
    for part in subscripts(node):
        value = part.value if isinstance(part, ast.Constant) else part
        if isinstance(value, str | int):
            held.setdefault(type(value).__name__, []).append(value)
        elif value is None:
            none = True
        else:
            raise error_at(
                part,
                Code.INVALID_TYPE_FORM,
                "a `Literal` holds `str`, `int` and `bool` values and `None`",
                help_only("annotate the enum, which already lists its values"),
            )
    return held, none


def same_literal(a: Type, b: Type) -> bool:
    return isinstance(a, LitT) and isinstance(b, LitT) and a.name == b.name


def merged_literals(members: list[Type]) -> list[Type]:
    merged: list[Type] = []
    for m in members:
        at = next((k for k, o in enumerate(merged) if same_literal(o, m)), None)
        held = None if at is None else merged[at]
        if at is not None and isinstance(held, LitT) and isinstance(m, LitT):
            merged[at] = joined_literal(held, m)
        else:
            merged.append(m)
    return merged


def varying(parts: list[ast.expr]) -> bool:
    return len(parts) == 2 and is_ellipsis(parts[1])


def kept_class(cx: FnCtxt, name: str) -> str:
    if cx.exceptions.holds(name):
        raised = f"test the value where it is raised, and write one `raise {name}(...)` for each class"
        return f"{raised}; a dict that only counts or looks up classes has `type(e).__name__` as its key"
    called = any(name in held for held in (cx.new_types, cx.record_nodes, cx.generic_classes))
    passed = "a lambda that calls it" if called else "the class itself"
    return f"write `Callable[[...], {name}]` with the types `{name}(...)` takes, and pass {passed}"


def no_stored_type(cx: FnCtxt, node: ast.expr) -> CompileError | None:
    if is_none(node):
        message = "`None` alone is no type for a value that is stored"
        advice = "name the type it may also have, as `str | None`, in each part of a tuple"
        return error_at(node, Code.INVALID_TYPE_FORM, message, help_only(advice))
    if isinstance(node, ast.Subscript) and named(node.value, ("type",)):
        message = f"`{source_text(node)}` is a class kept as a value"
        return error_at(node, Code.INVALID_TYPE_FORM, message, help_only(kept_class(cx, source_text(node.slice))))
    return None


def named_classes(cx: FnCtxt) -> list[str]:
    return [*cx.classes, *cx.generic_classes, *cx.record_nodes, *cx.enums]


def not_a_type(cx: FnCtxt, node: ast.expr) -> CompileError:
    if isinstance(node, ast.Name) and node.id in NO_RETURN:
        return misplaced_no_return(node, node.id)
    if isinstance(node, ast.Name) and node.id in UNTYPED:
        return untyped_error(node, node.id, Code.INVALID_TYPE_FORM)
    if isinstance(node, ast.Name) and node.id in CONTAINERS:
        return error_at(node, Code.INVALID_TYPE_FORM, f"`{node.id}` does not say what it holds", help_only(DESCRIBE))
    if generic_name(node) in CONTRACTS:
        message = f"`{generic_name(node)}[...]` is written around {CONTRACT_PLACE[generic_name(node) == BORROW]}"
        return error_at(node, Code.INVALID_TYPE_FORM, message)
    known = [*written_names(cx.errors, node, named_classes(cx)), *cx.new_types, *PRIMS, *GENERICS]
    fix = near_fix(cx.errors, node, node.id, known) if isinstance(node, ast.Name) else None
    return undefined(node, source_text(node), Code.INVALID_TYPE_FORM, f"unknown type `{source_text(node)}`", fix)


def constant_value(cx: FnCtxt, value: ast.expr, expected: Type | None, name: str) -> ast.expr:
    validate_constant_shape(value, cx.new_types, "a default value", enums=cx.enums)
    t = constant_type(cx, value, expected)
    if expected is not None and t != expected and not wrapped_by(t, expected):
        raise mismatch(value, t, name, expected)
    return fold(value, members_read(cx, value))


def members_read(cx: FnCtxt, value: ast.expr) -> dict[ast.expr, object]:
    found: dict[ast.expr, object] = {}
    for e in [n for n in walk(value) if isinstance(n, ast.Attribute)]:
        t = cx.types.get(e)
        if isinstance(t, EnumT) and cx.enums[t.name].value_type() == cx.value_reads.get(e):
            found[e] = cx.enums[t.name].values[cx.members[e]]
    return found


def constant_type(cx: FnCtxt, value: ast.expr, expected: Type | None) -> Type:
    if isinstance(value, ast.Call) and named(value.func, cx.new_types):
        made = new_type(cx, value.func.id)
        t = constant_type(cx, value.args[0], PRIMS[made.name])
        if t != PRIMS[made.name] or isinstance(t, NewT):
            raise mismatch(value.args[0], t, value.func.id, PRIMS[made.name])
        cx.types[value] = made
        return refined_slot(value, made, expected)
    if not is_frozen_call(value):
        return cx.enter.expr(cx, value, expected, Mode.READ)
    hint = expected.elem if isinstance(expected, FrozenSetT) else None
    if not value.args:
        if hint is None:
            raise error_at(
                value,
                Code.MISSING_ANNOTATION,
                "cannot infer the type of `frozenset()`",
                help_only("annotate it like `NAMES: frozenset[str] = frozenset()`"),
            )
        return FrozenSetT(hint)
    arg = value.args[0]
    items = display_items(arg) or [arg]
    types = {constant_type(cx, item, hint) for item in items}
    if len(types) != 1:
        raise error_at(
            arg, Code.MISMATCHED_TYPES, f"set items must share one type, got {', '.join(sorted(map(show, types)))}"
        )
    return frozenset_type(types.pop(), value)


def resolve(cx: FnCtxt, node: ast.expr, allow_none: bool = False) -> Type:
    node = unquoted(node)
    inner, extra = annotated_parts(node)
    if extra:
        return resolve(cx, inner, allow_none)
    reject_bare_name(cx, node)
    named = named_type(cx, node.id) if isinstance(node, ast.Name) else None
    if named is not None:
        return named
    if allow_none and is_none(node):
        return NONE
    parts = union_parts(node)
    if parts is not None:
        return resolved_union(cx, node, parts)
    made = generic_type(cx, node) if isinstance(node, ast.Subscript) else None
    if made is not None:
        return made
    if final_type(node) is not node:
        raise error_at(
            node,
            Code.INVALID_TYPE_FORM,
            "`Final` marks a module constant; a local or a field cannot be declared final",
        )
    if isinstance(node, ast.Name) and node.id in (UNKNOWN, *cx.errors.gone):
        raise CompileError()
    raise no_stored_type(cx, node) or package_type(cx, node) or not_a_type(cx, node)


def result_type(cx: FnCtxt, node: ast.expr) -> Type:
    return NEVER if named(unquoted(node), NO_RETURN) else resolve(cx, node, allow_none=True)


def reject_bare_name(cx: FnCtxt, node: ast.expr) -> None:
    if isinstance(node, ast.Name) and node.id in cx.type_vars and node.id not in cx.type_args:
        raise error_at(
            node,
            Code.INVALID_GENERIC,
            f"`{node.id}` is a type variable, so it appears only in a function whose parameters use it or a class "
            "that lists it in `Generic[...]`",
        )
    if isinstance(node, ast.Name) and node.id in cx.generic_classes:
        params = ", ".join(cx.generic_classes[node.id])
        letters = " and ".join(f"`{name}`" for name in cx.generic_classes[node.id])
        raise error_at(
            node,
            Code.INVALID_GENERIC,
            f"`{node.id}` is generic, so it names its type arguments, as `{node.id}[{params}]`",
            help_only(f"write in place of {letters} the type it holds here"),
        )


def generic_Literal(cx: FnCtxt, node: ast.Subscript) -> Type:
    held, none = literal_values(node)
    members = [literal_type(name, tuple(dict.fromkeys(values))) for name, values in held.items()]
    if not members:
        raise error_at(node, Code.INVALID_TYPE_FORM, "a `Literal` of only `None` is `None`", help_only("write `None`"))
    return union_type(cx, node, members, none)


def generic_list(cx: FnCtxt, node: ast.Subscript) -> Type:
    return ListT(resolve(cx, node.slice))


def generic_set(cx: FnCtxt, node: ast.Subscript) -> Type:
    return set_type(resolve(cx, node.slice), node)


def generic_frozenset(cx: FnCtxt, node: ast.Subscript) -> Type:
    return frozenset_type(resolve(cx, node.slice), node)


def generic_tuple(cx: FnCtxt, node: ast.Subscript) -> Type:
    parts = subscripts(node)
    if varying(parts):
        return VarTupleT(resolve(cx, parts[0]))
    return TupleT(tuple(resolve(cx, e) for e in parts))


def named_type(cx: FnCtxt, name: str) -> Type | None:
    if name == "Self" or name in cx.type_vars:
        return cx.self_type if name == "Self" else cx.type_args.get(name)
    if name in cx.classes:
        if cx.classes[name].protocol:
            cx.stored_protocols.add(name)
        return class_type(cx, name)
    if name in cx.enums:
        return cx.enums[name].type()
    if name in cx.record_nodes:
        return record_type(cx, name)
    return declared_type(cx, name)


def declared_type(cx: FnCtxt, name: str) -> Type | None:
    if name == "Any" and JSON_VALUE in cx.classes:
        return JSONV
    if name in JSON_CONTAINERS and JSON_VALUE in cx.classes:
        return JSON_CONTAINERS[name]
    if name in cx.type_aliases:
        return alias_type(cx, name)
    if name in cx.new_types:
        return new_type(cx, name)
    scoped = cx.libraries.scoped_type(name, cx.module.brought)
    if scoped is None and cx.exceptions.holds(name):
        return EXCEPTION
    return scoped or held_type(cx, name)


def held_type(cx: FnCtxt, name: str) -> Type | None:
    return PRIMS.get(name) or cx.libraries.types.get(name) or cx.libraries.hidden.get(name)


def alias_type(cx: FnCtxt, name: str) -> Type:
    value = cx.type_aliases[name]
    if name in cx.resolving:
        raise error_at(value, Code.INVALID_TYPE_FORM, f"the type alias `{name}` names itself")
    cx.resolving.add(name)
    try:
        return resolve(cx, value, True)
    finally:
        cx.resolving.discard(name)


def new_type(cx: FnCtxt, name: str) -> NewT:
    base = resolve(cx, cx.new_types[name].args[1])
    if not isinstance(base, Prim) or base.name not in PRIMS:
        raise error_at(
            cx.new_types[name].args[1],
            Code.INVALID_TYPE_FORM,
            f"`{name}` is made from {show(base)}, and typethon makes a `NewType` only from int, float, bool or str",
            help_only("make a `@dataclass` class with a field of that type"),
        )
    kind = cx.libraries.distinct_named(name)
    return NewT(base.name, name, None if kind is None else kind.twin)


def record_type(cx: FnCtxt, name: str) -> NamedT:
    if name in cx.records:
        return cx.records[name]
    node = cx.record_nodes[name]
    if name in cx.resolving:
        raise error_at(
            node,
            Code.INVALID_CLASS_DEFINITION,
            f"NamedTuple `{name}` contains itself by value",
            help_only("hold it in a list, which can be empty"),
        )
    cx.resolving.add(name)
    fields = [item for item in node.body if is_field(item)]
    loose = {(name, field_name(f)): f for f in fields if loose_annotation(f.target) is not None}
    cx.loose_records |= loose
    elems = tuple(LOST if (name, field_name(f)) in loose else resolve(cx, f.annotation) for f in fields)
    cx.records[name] = NamedT(elems, name, tuple(field_name(f) for f in fields))
    cx.resolving.discard(name)
    return cx.records[name]


def defaults_of(cx: FnCtxt, node: ast.ClassDef, scope: dict[str, ast.expr]) -> None:
    t = record_type(cx, node.name)
    fields = [item for item in node.body if is_field(item)]
    cx.record_defaults[node.name] = [
        None if f.value is None else constant_value(cx, inline_value(f.value, scope), ft, field_name(f))
        for f, ft in zip(fields, t.elems, strict=True)
    ]


def generic_Optional(cx: FnCtxt, node: ast.Subscript) -> Type:
    return resolved_union(cx, node, [node.slice, ast.Constant(None)])


def generic_Union(cx: FnCtxt, node: ast.Subscript) -> Type:
    return resolved_union(cx, node, subscripts(node))


def resolved_union(cx: FnCtxt, node: ast.expr, parts: list[ast.expr]) -> Type:
    nones = sum(map(is_none, parts))
    given = 0
    members: list[Type] = []
    for part in parts:
        t = NONE if is_none(part) else resolve(cx, part)
        given += isinstance(t, OptT) and (GIVEN in vars(part) or named(part, cx.type_args))
        nones += isinstance(t, OptT)
        t = t.inner if isinstance(t, OptT) else t
        members += t.declared() if isinstance(t, UnionT) else [] if t == NONE else [t]
    if nones - given > 1:
        raise error_at(node, Code.INVALID_TYPE_FORM, "`None` appears twice in this type")
    return told_apart(union_type(cx, node, merged_literals(members), nones > 0), vars(node).get(TOLD_BY, ""))


def told_apart(t: Type, key: str) -> Type:
    if isinstance(t, OptT):
        return OptT(told_apart(t.inner, key))
    return replace(t, told_by=key) if key and isinstance(t, UnionT) else t


def reject_beside_protocol(cx: FnCtxt, node: ast.expr, members: list[Type]) -> None:
    objects = [m for m in members if isinstance(m, ClassT | DynT)]
    proto = next((m for m in objects if m.name in cx.module.markers.protocols), None)
    other = next((m for m in objects if m != proto), None)
    if proto is not None and other is not None:
        raise error_at(
            node,
            Code.INVALID_TYPE_FORM,
            f"a union cannot hold both {show(other)} and {show(proto)}: "
            f"an object of a class that fits `{show(proto)}` could be held as either",
            help_only(f"annotate `{show(proto)}`, or list the classes without the protocol"),
        )


def joined_distinct(cx: FnCtxt, members: list[Type]) -> list[Type]:
    found = next((m for m in members if isinstance(m, NewT) and cx.libraries.distinct_named(m.label)), None)
    base = None if found is None else next((m for m in members if type(m) is Prim and m == found), None)
    if found is None or base is None:
        return members
    label = f"{found.name} | {found.label}"
    twin = found.twin and replace(found.twin, shown=f"{found.name} | {found.twin.name}")
    either = EitherT(found.name, label, twin, found.label)
    return [either if m is found else m for m in members if m is not base]


def union_type(cx: FnCtxt, node: ast.expr, members: list[Type], none: bool) -> Type:
    reject_beside_protocol(cx, node, members)
    members = joined_distinct(cx, members)
    bases = {name: c.base for name, c in cx.classes.items() if c.base is not None}
    inner = members[0] if len(members) == 1 else union_of(members, node, bases)
    return OptT(inner) if none else inner


def pinned_iterator(node: ast.expr, name: str, fix: Fix | None = None) -> CompileError:
    message = f"`{name}[...]` is only the return type of {ITERATORS[name]}"
    return error_at(node, Code.PINNED_ITERATOR, message, fix or help_only(PINNED))


def generic_Iterator(cx: FnCtxt, node: ast.Subscript) -> Type:
    assert isinstance(node.value, ast.Name)
    raise pinned_iterator(node, node.value.id)


def concrete_fix(cx: FnCtxt, node: ast.Subscript) -> Fix:
    source = cx.errors.text_at(node)
    names = [n.value for n in walk(node) if isinstance(n, ast.Subscript) and named(n.value, CONCRETE)]
    edits = tuple(replaced(n, CONCRETE[n.id]) for n in names if isinstance(n, ast.Name) and is_written(source, n))
    said = f"write `{tree_text(NameMap(CONCRETE).visit(copied(node)))}`"
    return Fix(said, Applicability.SAFE, edits) if len(edits) == len(names) else help_only(said)


def generic_Sequence(cx: FnCtxt, node: ast.Subscript) -> Type:
    assert isinstance(node.value, ast.Name)
    raise error_at(
        node,
        Code.INVALID_GENERIC,
        f"`{node.value.id}[...]` is only the type of a parameter of a top-level function or a method",
        concrete_fix(cx, node),
    )


def abstract_type(cx: FnCtxt, func: Func, arg: ast.arg, ann: ast.Subscript, kind: str) -> Type:
    if kind == "Mapping":
        return generic_dict(cx, ann)
    if arg.arg not in func.patterns:
        generic_Sequence(cx, ann)
    elem = resolve(cx, ann.slice)
    return cx.given.get(arg.arg) or (VarTupleT(elem) if kind in BY_INDEX else ListT(elem))


def generic_Callable(cx: FnCtxt, node: ast.Subscript) -> Type:
    sig = callable_type(cx, node)
    if diverges(sig):
        ret = subscripts(node)[-1]
        raise misplaced_no_return(ret, source_text(ret))
    return BoxFnT(sig)


def given_none(cx: FnCtxt, e: ast.expr) -> bool:
    if isinstance(e, ast.Constant) and e.value is None:
        cx.types[e], cx.uses[e] = NONE, Mode.OWN
        return True
    return False


def callable_type(cx: FnCtxt, node: ast.Subscript) -> FnT:
    parts = pair(node, "a `Callable` lists its parameter types and its return type, like `Callable[[int], str]`")
    if not isinstance(parts[0], ast.List):
        raise error_at(
            parts[0], Code.INVALID_TYPE_FORM, "a `Callable` lists its parameter types, like `Callable[[int], str]`"
        )
    given = [contract_of(unquoted(p)) for p in parts[0].elts]
    taken = [(resolve(cx, p), Mode(mode or Mode.READ.value)) for mode, p in given]
    return callable_of(taken, called_result_type(cx, parts[1]))


def called_result_type(cx: FnCtxt, node: ast.expr) -> Type:
    waited = awaited_part(node)
    return result_type(cx, node) if waited is None else future_of_call(result_type(cx, waited))


def generic_Awaitable(cx: FnCtxt, node: ast.Subscript) -> Type:
    waited = awaited_part(node)
    assert waited is not None
    raise error_at(
        node,
        Code.INVALID_TYPE_FORM,
        f"`{source_text(node.value)}[...]` is only the result of a `Callable[...]`, as a coroutine is awaited or "
        "started as a task where a call makes it",
        help_only(
            f"pass the function, as `Callable[[], Awaitable[{source_text(waited)}]]`, or `await` first and pass the "
            f"`{source_text(waited)}`; a function that gives one is an `async def` with `-> {source_text(waited)}`"
        ),
    )


def generic_dict(cx: FnCtxt, node: ast.Subscript) -> Type:
    name = generic_name(node)
    parts = pair(node, f"a `{name}` type needs a key and a value type, like `{name}[str, int]`")
    key, value = (resolve(cx, e) for e in parts)
    return dict_type(key, value, node)


GENERICS: dict[str, Callable[..., Type]] = {
    "list": generic_list,
    "dict": generic_dict,
    "set": generic_set,
    "frozenset": generic_frozenset,
    "tuple": generic_tuple,
    "Optional": generic_Optional,
    "Union": generic_Union,
    "Iterator": generic_Iterator,
    "AsyncIterator": generic_Iterator,
    "Callable": generic_Callable,
    "Awaitable": generic_Awaitable,
    "Coroutine": generic_Awaitable,
    "Literal": generic_Literal,
    "Sequence": generic_Sequence,
    "Collection": generic_Sequence,
    "Iterable": generic_Sequence,
    "Mapping": generic_Sequence,
}


def generic_type(cx: FnCtxt, node: ast.Subscript) -> Type | None:
    name = generic_name(node) or ""
    if name in cx.generic_classes:
        return cx.enter.class_instance(cx, node)
    if name in GENERICS:
        return GENERICS[name](cx, node)
    made = cx.libraries.generics.get(dotted_name(node.value) or "")
    return None if made is None else made(resolve(cx, node.slice, allow_none=True))
