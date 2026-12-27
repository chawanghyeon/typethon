import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Fix, error_at, help_only
from typethon.middle.program import Rewrite
from typethon.middle.types import (
    BOOL,
    FROM_ANY,
    INT,
    JSONV,
    KEEP_ANY,
    NONE,
    OPEN_ANY,
    DictT,
    EnumT,
    ListT,
    Mode,
    NewT,
    OpaqueT,
    OptT,
    Type,
    UnionT,
    json_shaped,
    present,
    runtime_class,
)
from typethon.syntax.astutil import placed
from typethon.typeck.annotations import declared_type
from typethon.typeck.any_conversions import any_conversion
from typethon.typeck.lineage import record_names
from typethon.typeck.method_calls import operator_call
from typethon.typeck.narrowing import (
    EXCLUDED,
    HELD,
    KIND_TYPES,
    NUMBER,
    NUMERIC,
    TABLES,
    any_held,
    kill_paths,
    path_key,
    stays_any,
)
from typethon.typeck.state import FnCtxt, Narrowed

TESTED = "test `dict`, `list`, `tuple`, `str`, `int`, `float` or `bool`, or compare it with None"


def in_union(name: str) -> Fix:
    return help_only(f"write what it takes in place of `Any`, as the union `{name} | str | int`")


def holds_type(cx: FnCtxt, name: str) -> bool:
    return name in cx.classes or name in cx.enums or isinstance(declared_type(cx, name), NewT | OpaqueT)


def opening(cx: FnCtxt, e: ast.expr, expected: Type | None, use: Mode) -> tuple[str, Type] | None:
    t = any_held(cx, e)
    if t is None:
        return None
    cx.json_calls.pop(e, None)
    cx.value_reads.pop(e, None)
    cx.opened_reads.discard(e)
    conversion = None if stays_any(cx, e, t) else any_read(cx, e, t, expected, use)
    if conversion is None:
        cx.whole.add(e)
        return None
    cx.whole.discard(e)
    kept = conversion == KEEP_ANY
    if not kept:
        cx.opened_reads.add(e)
    return conversion, JSONV if kept else t


def any_read(cx: FnCtxt, e: ast.expr, t: Type, expected: Type | None, use: Mode) -> str | None:
    if use is Mode.INOUT:
        kill_paths(cx, {path_key(cx, e)}, set())
        return None
    table = isinstance(t, DictT | ListT)
    kept = expected == JSONV or (expected is None and t in (INT, JSONV))
    if use is Mode.OWN and not table and kept:
        return KEEP_ANY
    if t == JSONV or takes_any(cx, e, t, expected):
        return None
    return OPEN_ANY if table else FROM_ANY


def takes_any(cx: FnCtxt, e: ast.expr, t: Type, expected: Type | None) -> bool:
    wanted = present(expected)
    if expected is None or wanted is None or wanted == JSONV:
        return wanted == JSONV
    exact = not isinstance(expected, OptT | UnionT)
    if exact and (e in cx.hinted or not json_shaped(expected, record_names(cx))):
        return False
    name = runtime_class(wanted)
    fits = name == runtime_class(t) or name not in KIND_TYPES
    if fits:
        cx.hinted.discard(e)
    return fits


def rewrap(cx: FnCtxt, e: ast.expr, expected: Type) -> Type:
    return any_conversion(cx, e, FROM_ANY, expected)


def is_kind(cx: FnCtxt, e: ast.expr, value: ast.expr, kinds: str) -> ast.Call:
    return operator_call(cx, e, "$is_kind", [value, placed(ast.Constant(kinds), e)], JSONV)[0]


def kind_test(cx: FnCtxt, e: ast.expr, value: ast.expr, names: list[str], asked: Rewrite) -> Type:
    cx.rewrites[e] = asked
    key = path_key(cx, value)
    if key is None:
        return BOOL
    others: Narrowed = {f"{key}{EXCLUDED}{name}": NONE for name in TABLES if name in names}
    held: Narrowed = {} if set(names) & set(TABLES) else {f"{key}{EXCLUDED}{name}": NONE for name in TABLES}
    only = tested_kind(cx, names[0]) if len(names) == 1 else None
    if only is not None:
        held = {f"{key}{HELD}": only[0]}
    elif held:
        held[f"{key}{HELD}"] = JSONV
    if len(names) > 1 and set(names) <= {*NUMERIC}:
        held[f"{key}{NUMBER}"] = NONE
    cx.instance_tests[e] = (others, held) if asked.negate else (held, others)
    return BOOL


def kept_types(cx: FnCtxt, name: str) -> tuple[Type, tuple[str, ...]] | None:
    kind = cx.libraries.distinct_named(name)
    if kind is not None:
        covered = [k for k in cx.libraries.distinct.values() if k is kind or kind.name in k.above]
        return JSONV, tuple(k.twin.text_class for k in covered if k.twin is not None)
    if name in cx.enums:
        return None if cx.enums[name].data else (EnumT(name), (name,))
    t = declared_type(cx, name)
    if not isinstance(t, OpaqueT) or t.rules.json is None:
        return None
    every = {**cx.libraries.types, **cx.libraries.scoped_types}
    return t, (t.name, *(other for other, held in every.items() if t.name in held.rules.above))


def tested_kind(cx: FnCtxt, name: str) -> tuple[Type, tuple[str, ...]] | None:
    if name in KIND_TYPES:
        return KIND_TYPES[name], (name, "bool") if name == "int" else (name,)
    return kept_types(cx, name)


def any_test(cx: FnCtxt, e: ast.Call, value: ast.expr, tested: list[ast.Name]) -> Type:
    names = [name.id for name in tested]
    others = " | ".join(name for name in names if name not in KIND_TYPES and holds_type(cx, name))
    kinds: list[str] = []
    for name in names:
        found = tested_kind(cx, name)
        if found is None:
            raise error_at(
                value,
                Code.INVALID_ARGUMENT_TYPE,
                f"an `Any` holds a JSON value, so `isinstance` cannot tell whether it is a `{name}`",
                in_union(others) if others else help_only(TESTED),
            )
        kinds += found[1]
    return kind_test(cx, e, value, names, Rewrite(is_kind(cx, e, value, "|".join(kinds))))
