import ast
from collections.abc import Mapping
from dataclasses import dataclass
from functools import cached_property

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    FILE_START,
    Applicability,
    CompileError,
    Fix,
    already_named,
    error_at,
    error_in,
    help_only,
    replaced,
)
from typethon.lowering.dataclass_init import ordered_fields
from typethon.middle.datetimes import class_of
from typethon.middle.program import (
    INIT,
    Class,
    Func,
    Param,
    ParamKind,
    Var,
    boxed_classes,
    held_classes,
    public,
    shown_name,
)
from typethon.middle.special import CHANGING, SPECIAL
from typethon.middle.types import (
    BOOL,
    EXCEPTION,
    EXCEPTIONS,
    FLOAT,
    HIDDEN_TYPES,
    INFERRED,
    INT,
    JSON_VALUE,
    JSONV,
    NEVER,
    NONE,
    PRIMS,
    STR,
    TEMPORALS,
    AsyncIterT,
    BoxFnT,
    ClassT,
    CoroT,
    DictT,
    DynT,
    EnumT,
    FnT,
    FrozenSetT,
    IterT,
    Kind,
    ListT,
    LitT,
    Mode,
    NamedT,
    NewT,
    OptT,
    ParamT,
    Prim,
    TaskT,
    TupleT,
    Type,
    UnionT,
    VarTupleT,
    dict_type,
    diverges,
    frozenset_type,
    immutable,
    is_copy,
    joined_literal,
    may_return,
    present,
    refined_slot,
    set_type,
    show,
    undecided,
    union_of,
)
from typethon.resolve.consteval import fold
from typethon.resolve.resolve import inline_value
from typethon.syntax.annotation_parts import annotated_parts
from typethon.syntax.astutil import (
    called_name,
    display_items,
    every_arg,
    field_name,
    generic_name,
    int_literal,
    is_coroutine,
    is_ellipsis,
    is_none,
    named,
    source_text,
    subscripts,
    type_names,
    union_parts,
    unquoted,
)
from typethon.syntax.contracts import BORROW, CONTRACTS, lends_result, written_contract
from typethon.syntax.walk import walk
from typethon.typeck.context import CheckContext
from typethon.typeck.inferred_params import PENDING
from typethon.validate.class_shape import final_type, is_field, method_decorator
from typethon.validate.dataclass_shape import Factory, factory_expr, field_info
from typethon.validate.generator_types import iterated_type, yields
from typethon.validate.imports import (
    IMPORTED_MODULES,
    IMPORTED_NAMES,
    NO_RETURN,
    UNTYPED,
    misplaced_no_return,
    untyped_error,
)
from typethon.validate.syntax import (
    ABSTRACT,
    BUILTINS,
    is_callable,
    is_frozen_call,
    is_generic,
    undefined,
    validate_constant_shape,
)

GENERICS = (
    "list",
    "dict",
    "set",
    "frozenset",
    "tuple",
    "Optional",
    "Union",
    "Iterator",
    "AsyncIterator",
    "Callable",
    "Literal",
    *ABSTRACT,
    "Mapping",
    "asyncio_Task",
)
BARE_CONTAINERS: dict[str, Type] = {"dict": DictT(STR, JSONV), "list": ListT(JSONV)}
CONTRACT_PLACE = ("the whole type of a parameter", "the whole result of a function")
KEPT_FROM_PYTHON = "return a copy, or keep it from Python with a name that starts with `_` or an `__all__` without it"
PINNED = "an iterator stays in the variable or loop its generator call made, so it never moves once it has started"
RESERVED = BUILTINS | set(PRIMS) | set(GENERICS) | (set(IMPORTED_NAMES) - {"field"}) | set(IMPORTED_MODULES)
RESERVED |= {"None", "True", "False"}
UNSHADOWED = {*PRIMS, *GENERICS}
EXACT_WHOLE = 2**53
MODE_KIND = {Mode.READ: Kind.READ, Mode.INOUT: Kind.INOUT, Mode.OWN: Kind.OWN}


def signed_literal(e: ast.expr) -> int | None:
    if isinstance(e, ast.UnaryOp) and isinstance(e.op, ast.USub):
        whole = int_literal(e.operand)
        return None if whole is None else -whole
    return int_literal(e)


def float_fix(node: ast.AST, got: Type, wanted: Type) -> Fix | None:
    if not isinstance(node, ast.expr) or got != INT or present(wanted) != FLOAT:
        return None
    whole = signed_literal(node)
    exact = whole is not None and abs(whole) <= EXACT_WHOLE
    text = f"{whole}.0" if exact else f"float({source_text(node)})"
    return Fix(f"make it a float: `{text}`", Applicability.UNSAFE, (replaced(node, text),))


def unassignable(node: ast.AST, got: Type, wanted: Type, place: str) -> CompileError:
    message = f"cannot assign {show(got)} to {place} of type {show(wanted)}"
    return error_at(node, Code.INVALID_ASSIGNMENT, message, float_fix(node, got, wanted))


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


def has_parameter(func: Func, name: str) -> bool:
    return any(arg.arg == name for arg in every_arg(func.node))


def shadowable(name: str, func: Func | None) -> bool:
    if func is None or func.name == INIT:
        return False
    return has_parameter(func, name) or all(called_name(n) != name for n in walk(func.node) if isinstance(n, ast.Call))


def is_field_parameter(name: str, func: Func | None, classes: Mapping[str, Class]) -> bool:
    owner = classes.get(func.owner or "") if func is not None else None
    if func is None or owner is None or func.node.name != "__init__" or func.node.lineno != owner.node.lineno:
        return False
    return has_parameter(func, name)


def varying(parts: list[ast.expr]) -> bool:
    return len(parts) == 2 and is_ellipsis(parts[1])


def abstract_name(ann: ast.expr | None) -> str | None:
    if isinstance(ann, ast.Subscript) and isinstance(ann.value, ast.Name) and ann.value.id in (*ABSTRACT, "Mapping"):
        return ann.value.id
    return None


def not_a_type(node: ast.expr) -> CompileError:
    if isinstance(node, ast.Name) and node.id in NO_RETURN:
        return misplaced_no_return(node, node.id)
    if isinstance(node, ast.Name) and node.id in UNTYPED:
        return untyped_error(node, node.id, Code.INVALID_TYPE_FORM)
    if generic_name(node) in CONTRACTS:
        message = f"`{generic_name(node)}[...]` is written around {CONTRACT_PLACE[generic_name(node) == BORROW]}"
        return error_at(node, Code.INVALID_TYPE_FORM, message)
    return undefined(node, source_text(node), Code.INVALID_TYPE_FORM, f"unknown type `{source_text(node)}`")


@dataclass(frozen=True)
class Instance:
    type_args: dict[str, Type]
    given: dict[str, Type]


class Collector(CheckContext):
    self_type: ClassT | None
    open_names: set[str]

    @cached_property
    def reserved(self) -> set[str]:
        return RESERVED | set(self.libraries.imports)

    @cached_property
    def shadowed(self) -> set[str]:
        return self.reserved - UNSHADOWED - set(self.libraries.types)

    def declare(self, func: Func, node: ast.Name | ast.arg, kind: Kind, t: Type) -> None:
        name = node.id if isinstance(node, ast.Name) else node.arg
        self.check_name(name, node, func)
        shown = source_text(node) if name.startswith("$") else name
        func.vars[self.bindings.key(node) if isinstance(node, ast.Name) else name] = Var(kind, t, shown)

    def check_main(self) -> None:
        main = self.funcs.get("main")
        if main is None:
            raise error_in(FILE_START, Code.INVALID_ENTRY_POINT, "missing `def main() -> None`")
        if main.params or main.returned != NONE:
            raise error_at(main.node, Code.INVALID_ENTRY_POINT, "`main` takes no parameters and returns None")
        if main.coroutine != self.async_entry:
            how = "runs `asyncio.run(main())`" if main.coroutine else "calls `main()`"
            raise error_at(main.node, Code.INVALID_ENTRY_POINT, f"`main` is `async def`, so the guard {how}")

    def class_fields(self, node: ast.ClassDef) -> None:
        cls = self.classes[node.name]
        for item in ordered_fields(node):
            name, info = field_name(item), field_info(item)
            cls.fields[name] = self.resolve(item.annotation)
            if info.default is not None:
                cls.defaults[name] = self.default_of(node.name, info.default, cls.fields[name], name)
            if info.factory is not None:
                cls.factories[name] = factory_expr(info.factory)
            if info.kw_only:
                cls.keyword_only.add(name)
            if not info.compare:
                cls.uncompared.add(name)
            if not info.shown:
                cls.unshown.add(name)

    def constant_value(self, value: ast.expr, expected: Type | None, name: str) -> ast.expr:
        validate_constant_shape(value, self.new_types, "a default value", enums=self.enums)
        t = self.constant_type(value, expected)
        if expected is not None and t != expected:
            raise mismatch(value, t, name, expected)
        return fold(value, self.members_read(value))

    def members_read(self, value: ast.expr) -> dict[ast.expr, object]:
        found: dict[ast.expr, object] = {}
        for e in [n for n in walk(value) if isinstance(n, ast.Attribute)]:
            t = self.types.get(e)
            if isinstance(t, EnumT) and self.enums[t.name].value_type() == self.value_reads.get(e):
                found[e] = self.enums[t.name].values[self.members[e]]
        return found

    def constant_type(self, value: ast.expr, expected: Type | None) -> Type:
        if isinstance(value, ast.Call) and named(value.func, self.new_types):
            made = self.new_type(value.func.id)
            t = self.constant_type(value.args[0], PRIMS[made.name])
            if t != PRIMS[made.name] or isinstance(t, NewT):
                raise mismatch(value.args[0], t, value.func.id, PRIMS[made.name])
            self.types[value] = made
            return refined_slot(value, made, expected)
        if not is_frozen_call(value):
            return self.expr(value, expected, Mode.READ)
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
        types = {self.constant_type(item, hint) for item in items}
        if len(types) != 1:
            raise error_at(
                arg, Code.MISMATCHED_TYPES, f"set items must share one type, got {', '.join(sorted(map(show, types)))}"
            )
        return frozenset_type(types.pop(), value)

    def class_order(self) -> list[str]:
        order: list[str] = []
        state: dict[str, str] = {}
        boxed = boxed_classes(self.classes)

        def visit(name: str) -> None:
            if state.get(name) == "done":
                return
            if state.get(name) == "active":
                raise error_at(
                    self.classes[name].node,
                    Code.INVALID_CLASS_DEFINITION,
                    f"class `{name}` contains itself by value",
                    help_only(f"make the field `{name} | None`, which holds it on the heap, or hold it in a list"),
                )
            state[name] = "active"
            for target, optional in [e for t in self.classes[name].fields.values() for e in held_classes(t)]:
                if not (optional and target in boxed):
                    visit(target)
            state[name] = "done"
            order.append(name)

        for name in self.classes:
            visit(name)
        return order

    def resolve(self, node: ast.expr, allow_none: bool = False) -> Type:
        node = unquoted(node)
        inner, extra = annotated_parts(node)
        if extra:
            return self.resolve(inner, allow_none)
        self.reject_bare_name(node)
        named = self.named_type(node.id) if isinstance(node, ast.Name) else None
        if named is not None:
            return named
        if allow_none and is_none(node):
            return NONE
        parts = union_parts(node)
        if parts is not None:
            return self.union(node, parts)
        if generic_name(node) in self.generic_classes:
            assert isinstance(node, ast.Subscript)
            return self.class_instance(node)
        if generic_name(node) in GENERICS:
            return getattr(self, f"generic_{generic_name(node)}")(node)
        if final_type(node) is not node:
            raise error_at(
                node,
                Code.INVALID_TYPE_FORM,
                "`Final` marks a module constant; a local or a field cannot be declared final",
            )
        raise not_a_type(node)

    def result_type(self, node: ast.expr) -> Type:
        return NEVER if named(unquoted(node), NO_RETURN) else self.resolve(node, allow_none=True)

    def reject_bare_name(self, node: ast.expr) -> None:
        if isinstance(node, ast.Name) and node.id in self.type_vars and node.id not in self.type_args:
            raise error_at(
                node,
                Code.INVALID_GENERIC,
                f"`{node.id}` is a type variable, so it appears only in a function whose parameters use it or a class "
                "that lists it in `Generic[...]`",
            )
        if isinstance(node, ast.Name) and node.id in self.generic_classes:
            params = ", ".join(self.generic_classes[node.id])
            raise error_at(
                node,
                Code.INVALID_GENERIC,
                f"`{node.id}` is generic, so it names its type arguments, as `{node.id}[{params}]`",
            )

    def generic_Literal(self, node: ast.Subscript) -> Type:
        held, none = literal_values(node)
        members = [literal_type(name, tuple(dict.fromkeys(values))) for name, values in held.items()]
        if not members:
            raise error_at(
                node, Code.INVALID_TYPE_FORM, "a `Literal` of only `None` is `None`", help_only("write `None`")
            )
        return self.union_type(node, members, none)

    def generic_list(self, node: ast.Subscript) -> Type:
        return ListT(self.resolve(node.slice))

    def generic_set(self, node: ast.Subscript) -> Type:
        return set_type(self.resolve(node.slice), node)

    def generic_frozenset(self, node: ast.Subscript) -> Type:
        return frozenset_type(self.resolve(node.slice), node)

    def generic_tuple(self, node: ast.Subscript) -> Type:
        parts = subscripts(node)
        if varying(parts):
            return VarTupleT(self.resolve(parts[0]))
        return TupleT(tuple(self.resolve(e) for e in parts))

    def named_type(self, name: str) -> Type | None:
        if name == "Self" or name in self.type_vars:
            return self.self_type if name == "Self" else self.type_args.get(name)
        if name in self.classes:
            return self.class_type(name)
        if name in self.enums:
            return EnumT(name)
        if name in self.record_nodes:
            return self.record_type(name)
        return self.declared_type(name)

    def declared_type(self, name: str) -> Type | None:
        if name == "Any" and JSON_VALUE in self.classes:
            return JSONV
        if name in BARE_CONTAINERS and JSON_VALUE in self.classes:
            return BARE_CONTAINERS[name]
        if name in self.type_aliases:
            return self.alias_type(name)
        if name in self.new_types:
            return self.new_type(name)
        cls = class_of(name, self.temporal)
        if cls is None and (name in EXCEPTIONS or name in self.exceptions):
            return EXCEPTION
        return self.held_type(name) if cls is None else TEMPORALS[cls]

    def held_type(self, name: str) -> Type | None:
        return PRIMS.get(name) or self.libraries.types.get(name) or HIDDEN_TYPES.get(name)

    def alias_type(self, name: str) -> Type:
        value = self.type_aliases[name]
        if name in self.resolving:
            raise error_at(value, Code.INVALID_TYPE_FORM, f"the type alias `{name}` names itself")
        self.resolving.add(name)
        try:
            return self.resolve(value, True)
        finally:
            self.resolving.discard(name)

    def new_type(self, name: str) -> NewT:
        base = self.resolve(self.new_types[name].args[1])
        if not isinstance(base, Prim) or base.name not in PRIMS:
            raise error_at(
                self.new_types[name].args[1],
                Code.INVALID_TYPE_FORM,
                f"`{name}` is made from {show(base)}, and typethon makes a `NewType` only from int, float, bool or str",
                help_only("make a `@dataclass` class with a field of that type"),
            )
        return NewT(base.name, name)

    def class_type(self, name: str) -> ClassT | DynT:
        return DynT(name) if name in self.open_names else ClassT(name)

    def record_type(self, name: str) -> NamedT:
        if name in self.records:
            return self.records[name]
        node = self.record_nodes[name]
        if name in self.resolving:
            raise error_at(
                node,
                Code.INVALID_CLASS_DEFINITION,
                f"NamedTuple `{name}` contains itself by value",
                help_only("hold it in a list, which can be empty"),
            )
        self.resolving.add(name)
        fields = [item for item in node.body if is_field(item)]
        elems = tuple(self.resolve(f.annotation) for f in fields)
        self.records[name] = NamedT(elems, name, tuple(field_name(f) for f in fields))
        self.resolving.discard(name)
        return self.records[name]

    def defaults_of(self, node: ast.ClassDef, scope: dict[str, ast.expr]) -> None:
        t = self.record_type(node.name)
        fields = [item for item in node.body if is_field(item)]
        self.record_defaults[node.name] = [
            None if f.value is None else self.constant_value(inline_value(f.value, scope), ft, field_name(f))
            for f, ft in zip(fields, t.elems, strict=True)
        ]

    def generic_Optional(self, node: ast.Subscript) -> Type:
        return self.union(node, [node.slice, ast.Constant(None)])

    def generic_Union(self, node: ast.Subscript) -> Type:
        return self.union(node, subscripts(node))

    def union(self, node: ast.expr, parts: list[ast.expr]) -> Type:
        nones = sum(map(is_none, parts))
        members: list[Type] = []
        for part in parts:
            t = NONE if is_none(part) else self.resolve(part)
            nones += isinstance(t, OptT)
            t = t.inner if isinstance(t, OptT) else t
            members += t.declared() if isinstance(t, UnionT) else [] if t == NONE else [t]
        if nones > 1:
            raise error_at(node, Code.INVALID_TYPE_FORM, "`None` appears twice in this type")
        return self.union_type(node, merged_literals(members), nones > 0)

    def union_type(self, node: ast.expr, members: list[Type], none: bool) -> Type:
        bases = {name: c.base for name, c in self.classes.items() if c.base is not None}
        inner = members[0] if len(members) == 1 else union_of(members, node, bases)
        return OptT(inner) if none else inner

    def generic_Iterator(self, node: ast.Subscript) -> Type:
        raise error_at(
            node,
            Code.PINNED_ITERATOR,
            "`Iterator[...]` is only the return type of a generator function",
            help_only(PINNED),
        )

    def generic_AsyncIterator(self, node: ast.Subscript) -> Type:
        raise error_at(
            node,
            Code.PINNED_ITERATOR,
            "`AsyncIterator[...]` is only the return type of an async generator function",
            help_only(PINNED),
        )

    def generic_Sequence(self, node: ast.Subscript) -> Type:
        assert isinstance(node.value, ast.Name)
        raise error_at(
            node,
            Code.INVALID_GENERIC,
            f"`{node.value.id}[...]` is only the type of a parameter of a top-level function or a method",
            help_only("name the concrete type here, such as `list[int]`"),
        )

    generic_Iterable = generic_Mapping = generic_Sequence

    def abstract_type(self, func: Func, arg: ast.arg, ann: ast.Subscript, kind: str) -> Type:
        if kind == "Mapping":
            return self.generic_dict(ann)
        if arg.arg not in func.patterns:
            self.generic_Sequence(ann)
        elem = self.resolve(ann.slice)
        return self.given.get(arg.arg) or (VarTupleT(elem) if kind == "Sequence" else ListT(elem))

    def generic_Callable(self, node: ast.Subscript) -> Type:
        sig = self.callable_type(node)
        if diverges(sig):
            ret = subscripts(node)[-1]
            raise misplaced_no_return(ret, source_text(ret))
        return BoxFnT(sig)

    def given_none(self, e: ast.expr) -> bool:
        if isinstance(e, ast.Constant) and e.value is None:
            self.types[e], self.uses[e] = NONE, Mode.OWN
            return True
        return False

    def callable_type(self, node: ast.Subscript) -> FnT:
        parts = pair(node, "a `Callable` lists its parameter types and its return type, like `Callable[[int], str]`")
        if not isinstance(parts[0], ast.List):
            raise error_at(
                parts[0], Code.INVALID_TYPE_FORM, "a `Callable` lists its parameter types, like `Callable[[int], str]`"
            )
        return FnT(tuple(self.resolve(p) for p in parts[0].elts), self.result_type(parts[1]))

    def generic_asyncio_Task(self, node: ast.Subscript) -> Type:
        return TaskT(self.resolve(node.slice, allow_none=True))

    def return_type(self, node: ast.FunctionDef, name: str) -> Type:
        if node.returns is None and yields(node):
            return (AsyncIterT if is_coroutine(node) else IterT)(name, INFERRED)
        if node.returns is None:
            return CoroT(name, INFERRED) if is_coroutine(node) else INFERRED
        asynchronous = is_coroutine(node)
        if asynchronous and not yields(node):
            return CoroT(name, self.result_type(node.returns))
        item = iterated_type(unquoted(node.returns), asynchronous)
        if item is None:
            return self.result_type(node.returns)
        t = self.resolve(item, allow_none=True)
        if t == NONE:
            kind = "AsyncIterator" if asynchronous else "Iterator"
            raise error_at(item, Code.INVALID_GENERATOR, f"`{name}` yields values; an `{kind}[None]` yields nothing")
        return (AsyncIterT if asynchronous else IterT)(name, t)

    def generic_dict(self, node: ast.Subscript) -> Type:
        name = generic_name(node)
        parts = pair(node, f"a `{name}` type needs a key and a value type, like `{name}[str, int]`")
        key, value = (self.resolve(e) for e in parts)
        return dict_type(key, value, node)

    def method_signatures(self, node: ast.ClassDef) -> None:
        fields = self.classes[node.name].fields
        for item in node.body:
            if not isinstance(item, ast.FunctionDef):
                continue
            if item.name in fields:
                raise self.field_conflict(item, node.name)
            if f"{node.name}.{item.name}" in self.funcs:
                raise error_at(item, Code.NAME_CONFLICT, f"`{node.name}` already has a method `{item.name}`")
            func = self.signature(item, node.name)
            if item.name in SPECIAL and node.name not in self.generic_classes:
                self.special_signature(func, item)

    def special_signature(self, func: Func, node: ast.FunctionDef) -> None:
        name, special = node.name, SPECIAL[node.name]
        for param in [] if name in CHANGING else func.params:
            if param.mode is not Mode.READ:
                raise error_at(node, Code.INVALID_CLASS_DEFINITION, f"`{name}` takes `{param.name}` as read only")
        if special.result is not None and func.ret != special.result:
            raise error_at(
                node.returns or node,
                Code.INVALID_RETURN_TYPE,
                f"`{name}` returns {show(special.result)}, as CPython requires",
            )
        other = func.params[1].type if special.same_class else None
        owners = self.lineage(func.owner) if func.owner is not None else []
        if isinstance(other, DynT) and func.owner is not None:
            self.boxings.add((func.owner, other.name))
        if other is not None and not (isinstance(other, ClassT | DynT) and other.name in owners):
            raise error_at(
                node,
                Code.INVALID_CLASS_DEFINITION,
                f"`{name}` takes another `{func.owner}`, as typethon compares and orders objects of one class",
                help_only("annotate the parameter with the class itself, or `Self` in a class others inherit from"),
            )

    def field_conflict(self, item: ast.FunctionDef, owner: str) -> CompileError:
        return error_at(
            item,
            Code.NAME_CONFLICT,
            f"`{item.name}` is already a field of `{owner}`",
            help_only("choose another method name"),
        )

    def signature(
        self,
        node: ast.FunctionDef,
        owner: str | None = None,
        captured: tuple[Type, ...] = (),
        made: Instance | None = None,
    ) -> Func:
        name = node.name if owner is None else f"{owner}.{node.name}"
        if owner is None and (name in self.reserved or name in self.classes or name in self.funcs):
            raise already_named(node, name, "function")
        outer, given, receiver = self.type_args, self.given, self.self_type
        self.self_type = receiver if owner is None else ClassT(owner)
        free = set(self.type_vars) - set(self.class_args.get(owner or "", {}))
        generic = name not in self.lifted and is_generic(node, free)
        if made is not None:
            self.type_args, self.given = made.type_args, made.given
        else:
            self.type_args, self.given = self.type_parameters(node, free) if generic else dict(outer), {}
        try:
            lends = lends_result(node)
            func = Func(name, [], self.return_type(node, name), node, owner=owner, decorator=method_decorator(node))
            if func.ret == INFERRED and owner is not None and node.name in SPECIAL:
                func.ret = SPECIAL[node.name].result or INFERRED
            func.type_args = self.type_args
            func.borrows = lends and self.written_borrow(func, node)
            written = func.borrows and not undecided(func.returned)
            func.lends = written or (self.can_lend(name, node) and self.module.modes.lends(name))
            if generic:
                func.patterns = {
                    arg.arg: written_contract(arg.annotation)[1]
                    for arg in [*node.args.args, *node.args.kwonlyargs]
                    if arg.annotation is not None and type_names(arg.annotation) & free.union(ABSTRACT)
                }
            return self.signed(func, node, captured)
        finally:
            self.type_args, self.given, self.self_type = outer, given, receiver

    def written_borrow(self, func: Func, node: ast.FunctionDef) -> bool:
        if func.returned == NONE or immutable(func.returned):
            return False
        where, name = node.returns or node, shown_name(func.name)
        if func.generator or isinstance(func.ret, AsyncIterT):
            message = f"the iterator `{name}` gives already borrows what `{name}` reads"
            raise error_at(where, Code.INVALID_GENERATOR, message, help_only("leave out `borrow[...]`"))
        if not self.can_lend(func.name, node):
            message = f"Python calls `{name}`, and it cannot hold a borrow"
            raise error_at(where, Code.INVALID_EXPORT, message, help_only(KEPT_FROM_PYTHON))
        return True

    def type_parameters(self, node: ast.FunctionDef, free: set[str]) -> dict[str, Type]:
        if node.name == "__init__":
            raise error_at(
                node,
                Code.INVALID_GENERIC,
                "`__init__` cannot take a type variable or an abstract collection, as each field has one type",
                help_only("list the type variable in `Generic[...]` of the class, or take a `list`"),
            )
        a = node.args
        used = set().union(*(type_names(arg.annotation) for arg in [*a.args, *a.kwonlyargs]))
        missing = sorted(type_names(node.returns) & free - used)
        if missing:
            raise error_at(
                node.returns or node,
                Code.INVALID_GENERIC,
                f"`{missing[0]}` appears only in the return type, so no argument says what it is",
                help_only(f"take a parameter of a type that uses `{missing[0]}`"),
            )
        return self.type_args | {tv: ParamT(tv) for tv in sorted(used & free)}

    def signed(self, func: Func, node: ast.FunctionDef, captured: tuple[Type, ...]) -> Func:
        a = node.args
        defaults: list[ast.expr | None] = [None] * (len(a.args) - len(a.defaults))
        for i, (arg, default) in enumerate(zip(a.args, [*defaults, *a.defaults], strict=True)):
            if i < len(captured):
                self.add_param(func, arg, Param(arg.arg, captured[i], self.captured_mode(func, arg.arg), captured=True))
            else:
                self.parameter(func, arg, default, ParamKind.POSITIONAL)
        if a.vararg is not None:
            self.parameter(func, a.vararg, None, ParamKind.PACKED)
        for arg, default in zip(a.kwonlyargs, a.kw_defaults, strict=True):
            self.parameter(func, arg, default, ParamKind.KEYWORD)
        if a.kwarg is not None:
            self.parameter(func, a.kwarg, None, ParamKind.KWARGS)
        self.funcs[func.name] = func
        return func

    def captured_mode(self, func: Func, name: str) -> Mode:
        if isinstance(func.ret, AsyncIterT):
            return Mode.OWN
        lifted = self.lifted.get(func.name)
        return Mode.INOUT if lifted is not None and name in lifted.changes else Mode.READ

    def parameter(self, func: Func, arg: ast.arg, default: ast.expr | None, kind: ParamKind) -> None:
        written, ann = written_contract(arg.annotation) if arg.annotation is not None else (None, None)
        mode = Mode.READ if written is None else Mode(written)
        if mode is not Mode.READ:
            if kind is ParamKind.PACKED:
                raise error_at(
                    arg.annotation or arg,
                    Code.INVALID_INOUT,
                    f"`*{arg.arg}` is a new tuple of the extra arguments; it is not `inout` or `own`",
                )
            if kind is ParamKind.KWARGS:
                raise error_at(
                    arg.annotation or arg,
                    Code.INVALID_INOUT,
                    f"`**{arg.arg}` is a new dict of the extra keywords; it is not `inout` or `own`",
                )
            if is_callable(ann) and mode is Mode.INOUT:
                raise error_at(ann, Code.LENT_FUNCTION, "a function value is never changed; it is not `inout`")
        abstract = abstract_name(ann)
        if isinstance(ann, ast.Subscript) and abstract is not None:
            if mode is not Mode.READ:
                raise error_at(
                    ann, Code.INVALID_GENERIC, f"a `{abstract}` parameter is read-only; it is not `{mode.value}`"
                )
            t = self.abstract_type(func, arg, ann, abstract)
        else:
            t = (
                self.parameter_function(func, arg, ann, mode)
                if is_callable(ann)
                else self.resolve(ann)
                if ann is not None
                else self.unwritten(func, arg)
            )
        assert t is not None
        if func.receiver and not func.params and t != self.self_type:
            raise error_at(
                arg,
                Code.INVALID_TYPE_FORM,
                f"`self` is a `{func.owner}`",
                Fix(f"annotate it as `{func.owner}`", Applicability.SAFE, (replaced(ann, func.owner),))
                if ann and func.owner
                else None,
            )
        if default is not None and mode == Mode.INOUT:
            raise error_at(
                default, Code.INVALID_INOUT, "an `inout` parameter has no default; it changes the caller's variable"
            )
        t = VarTupleT(t) if kind is ParamKind.PACKED else DictT(STR, t) if kind is ParamKind.KWARGS else t
        keywords = kind is ParamKind.KWARGS
        taken = Mode.OWN if keywords else mode
        value = None if default is None else self.default_of(func.name, default, t, arg.arg)
        only = bool(vars(arg).get("positional_only"))
        param = Param(arg.arg, t, taken, value, kind, only=only)
        self.add_param(func, arg, param)

    def unwritten(self, func: Func, arg: ast.arg) -> Type | None:
        if func.receiver and not func.params:
            return self.self_type
        return PENDING

    def parameter_function(self, func: Func, arg: ast.arg, ann: ast.Subscript, mode: Mode) -> FnT | BoxFnT:
        sig = self.callable_type(ann)
        owned = mode is Mode.OWN
        return BoxFnT(may_return(sig)) if owned else sig

    def default_of(self, owner: str, default: ast.expr, t: Type, name: str) -> ast.expr:
        if isinstance(default, Factory):
            return default.value
        if t == PENDING:
            return default
        if not named(default, self.module.values):
            return self.constant_value(default, t, name)
        if owner in self.classes and not immutable(t):
            raise error_at(
                default,
                Code.INVALID_CONSTANT,
                f"every `{owner}` would share the one `{default.id}`, and CPython rejects a list, dict or set here",
                help_only(f"write `field(default_factory=lambda: {default.id}.copy())`"),
            )
        exports = self.module.exports
        if not self.module.executable and public(owner) and (exports is None or owner in exports):
            raise error_at(
                default,
                Code.INVALID_CONSTANT,
                f"`{owner}` is exported and cannot default to the module-level value `{default.id}`, which Python "
                "callers cannot pass",
                help_only(f"list in `__all__` only what Python calls, without `{owner}`"),
            )
        return default

    def add_param(self, func: Func, arg: ast.arg, param: Param) -> None:
        if (
            (func.generator or func.coroutine)
            and param.mode is Mode.READ
            and param.name not in func.patterns
            and immutable(param.type)
            and not is_copy(param.type)
        ):
            param.mode = Mode.OWN
        func.params.append(param)
        borrowed = param.captured and param.mode is Mode.READ
        self.declare(func, arg, Kind.CAPTURE if borrowed else MODE_KIND[param.mode], param.type)
