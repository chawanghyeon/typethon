import ast
from typing import TypeGuard

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, error_at, help_only
from typethon.libraries.pydantic.limits import (
    ENDLESS,
    ZONED,
    Limit,
    limit_settings,
    limited_name,
    text_setting,
)
from typethon.syntax.annotation_parts import annotated_parts, generic_name, is_annotated, union_parts
from typethon.syntax.arguments import with_defaults
from typethon.syntax.astutil import placed, source_text
from typethon.syntax.calls import called_name
from typethon.syntax.expressions import is_none
from typethon.syntax.walk import Transformer, walk

ALIASES: dict[str, tuple[str, dict[str, int]]] = {
    "PositiveInt": ("int", {"gt": 0}),
    "NegativeInt": ("int", {"lt": 0}),
    "NonPositiveInt": ("int", {"le": 0}),
    "NonNegativeInt": ("int", {"ge": 0}),
    "PositiveFloat": ("float", {"gt": 0}),
    "NegativeFloat": ("float", {"lt": 0}),
    "NonPositiveFloat": ("float", {"le": 0}),
    "NonNegativeFloat": ("float", {"ge": 0}),
    "FiniteFloat": ("float", {ENDLESS: 0}),
    "AwareDatetime": ("datetime", {ZONED: 1}),
    "NaiveDatetime": ("datetime", {ZONED: 0}),
    "$AwareDatetime": ("datetime.datetime", {ZONED: 1}),
    "$NaiveDatetime": ("datetime.datetime", {ZONED: 0}),
}
NUMBER_KEYS = ("gt", "ge", "lt", "le", "multiple_of")
SIZE_KEYS = ("min_length", "max_length")
CONSTRUCTORS: dict[str, tuple[str, tuple[str, ...]]] = {
    "conint": ("int", NUMBER_KEYS),
    "confloat": ("float", (*NUMBER_KEYS, ENDLESS)),
    "constr": ("str", (*SIZE_KEYS, "pattern", "strip_whitespace")),
    "conlist": ("list", SIZE_KEYS),
    "conset": ("set", SIZE_KEYS),
    "condecimal": ("Decimal", (*NUMBER_KEYS, ENDLESS, "max_digits", "decimal_places")),
}
LIMITERS: dict[str, tuple[str, ...]] = {
    "Field": (*NUMBER_KEYS, ENDLESS, *SIZE_KEYS, "pattern", "max_digits", "decimal_places", "discriminator"),
    "StringConstraints": (*SIZE_KEYS, "pattern", "strip_whitespace"),
}
ITEM_KEYS = {
    "int": NUMBER_KEYS,
    "float": (*NUMBER_KEYS, ENDLESS),
    "str": (*SIZE_KEYS, "pattern"),
}
HOOK_NAMES = ("AfterValidator", "BeforeValidator", "PlainSerializer")
CONSTRAINED = (*ALIASES, *CONSTRUCTORS)
ITEMS = ("list", "set")
ITEM_ADVICE = "test each in a `@field_validator`, or make it a field of a model of its own"


def is_constructor(node: ast.AST) -> bool:
    return isinstance(node, ast.expr) and called_name(node) in CONSTRUCTORS


def is_alias(node: ast.AST) -> TypeGuard[ast.Name]:
    return isinstance(node, ast.Name) and node.id in ALIASES


def is_off(value: ast.expr) -> bool:
    return is_none(value) or (isinstance(value, ast.Constant) and value.value is False)


def limit_values(call: ast.Call, name: str, keys: tuple[str, ...]) -> dict[str, ast.expr]:
    values: dict[str, ast.expr] = {}
    for kw in call.keywords:
        key = kw.arg
        if key == "strict" and is_off(kw.value):
            continue
        if key is None or key not in keys:
            raise error_at(kw.value, Code.UNSUPPORTED_SYNTAX, f"`{name}({key or '**'}=...)` is not supported")
        if not is_none(kw.value):
            values[key] = kw.value
    return values


def constructed(call: ast.Call) -> tuple[ast.expr, dict[str, ast.expr]]:
    name = called_name(call) or ""
    base, keys = CONSTRUCTORS[name]
    args = list(call.args)
    item = args.pop(0) if base in ITEMS and args else None
    if args or (base in ITEMS and item is None):
        what = "the type of the items as its one positional argument" if base in ITEMS else "keyword arguments only"
        raise error_at(call, Code.INVALID_ARGUMENTS, f"`{name}` takes {what}")
    kind: ast.expr = placed(ast.Name(base, ast.Load()), call)
    if item is not None:
        item = Items().visit(item)
        kind = placed(ast.Subscript(kind, item, ast.Load()), call)
    return kind, limit_values(call, name, keys)


def acts(meta: ast.AST) -> TypeGuard[ast.Call]:
    return isinstance(meta, ast.Call) and called_name(meta) in (*LIMITERS, *HOOK_NAMES)


def limits_in(metadata: list[ast.expr]) -> dict[str, ast.expr]:
    limits: dict[str, ast.expr] = {}
    for meta in metadata:
        name = called_name(meta) or ""
        if acts(meta) and (name not in LIMITERS or meta.args):
            message = f"`{source_text(meta)}` works on a whole model field, not here"
            raise error_at(meta, Code.UNSUPPORTED_SYNTAX, message, help_only(ITEM_ADVICE))
        if acts(meta):
            limits |= limit_values(meta, name, LIMITERS[name])
    return limits


def direct(annotation: ast.expr) -> tuple[ast.expr, dict[str, ast.expr]] | None:
    if is_alias(annotation):
        base, limits = ALIASES[annotation.id]
        return placed(ast.Name(base, ast.Load()), annotation), with_defaults({}, limits, annotation)
    if isinstance(annotation, ast.Call) and is_constructor(annotation):
        return constructed(annotation)
    if is_annotated(annotation):
        base, metadata = annotated_parts(annotation)
        inner, held = expand(base)
        return inner, held | limits_in(metadata)
    return None


def nullable_member(annotation: ast.expr) -> ast.expr | None:
    parts = union_parts(annotation)
    if parts is not None:
        rest = [p for p in parts if not is_none(p)]
        return rest[0] if len(rest) == 1 and len(parts) == 2 else None
    if generic_name(annotation) == "Optional" and isinstance(annotation, ast.Subscript):
        return annotation.slice
    return None


def replaced(annotation: ast.expr, member: ast.expr, base: ast.expr) -> ast.expr:
    if isinstance(annotation, ast.BinOp):
        left = base if annotation.left is member else annotation.left
        right = base if annotation.right is member else annotation.right
        return placed(ast.BinOp(left, annotation.op, right), annotation)
    assert isinstance(annotation, ast.Subscript)
    return placed(ast.Subscript(annotation.value, base, ast.Load()), annotation)


def nested(annotation: ast.expr) -> None:
    for node in walk(annotation):
        if isinstance(node, ast.expr) and (acts(node) or is_alias(node) or is_constructor(node)):
            message = f"`{source_text(node)}` limits a whole field or item, not one member of a union"
            raise error_at(node, Code.UNSUPPORTED_SYNTAX, message, help_only(ITEM_ADVICE))


def not_for_items(node: ast.expr, base: ast.expr, key: str) -> CompileError:
    if is_alias(node) and key == ZONED:
        message = f"`{source_text(node)}` is a whole field, not an item"
        advice = "write `datetime` there, and test each in a `@field_validator`"
    else:
        message, advice = f"`{key}` is not checked on an item that is a `{source_text(base)}`", ITEM_ADVICE
    return error_at(node, Code.UNSUPPORTED_SYNTAX, message, help_only(advice))


def item_limits(node: ast.expr, base: ast.expr, limits: dict[str, ast.expr]) -> dict[str, Limit]:
    allowed = ITEM_KEYS.get(base.id if isinstance(base, ast.Name) else "", ())
    stray = [key for key in limits if key not in allowed and not is_off(limits[key])]
    if stray:
        at = next((n for n in walk(node) if acts(n)), node) if is_annotated(node) else node
        raise not_for_items(at, base, stray[0])
    pattern = text_setting(limits, "pattern")
    return {**limit_settings(limits), **({} if pattern is None else {"pattern": pattern})}


def limited(node: ast.expr) -> ast.expr:
    found = direct(node)
    if found is None:
        return node
    values = item_limits(node, *found)
    if not values:
        return found[0]
    assert isinstance(found[0], ast.Name)
    return placed(ast.Name(limited_name(found[0].id, values), ast.Load()), node)


class Items(Transformer):
    def visit_Name(self, node: ast.Name) -> ast.expr:
        return limited(node)

    def visit_Call(self, node: ast.Call) -> ast.expr:
        return limited(node)

    def visit_Subscript(self, node: ast.Subscript) -> ast.expr:
        if is_annotated(node):
            return limited(node)
        if generic_name(node) == "Union":
            return self.members(node)
        self.generic_visit(node)
        return node

    def visit_BinOp(self, node: ast.BinOp) -> ast.expr:
        return self.members(node)

    def members(self, node: ast.Subscript | ast.BinOp) -> ast.expr:
        if nullable_member(node) is None:
            nested(node)
            return node
        self.generic_visit(node)
        return node


def expand(annotation: ast.expr) -> tuple[ast.expr, dict[str, ast.expr]]:
    found = direct(annotation)
    if found is not None:
        return found
    member = nullable_member(annotation)
    found = None if member is None else direct(member)
    if member is not None and found is not None:
        return replaced(annotation, member, found[0]), found[1]
    return Items().visit(annotation), {}


def joined(first: dict[str, ast.expr], second: dict[str, ast.expr]) -> dict[str, ast.expr]:
    for key, value in second.items():
        if key in first:
            raise error_at(value, Code.INVALID_ARGUMENTS, f"`{key}` is given twice, by the type and by `Field(...)`")
    return {**first, **second}


class Unconstrained(Transformer):
    def visit_Name(self, node: ast.Name) -> ast.expr:
        if is_alias(node) and isinstance(node.ctx, ast.Load):
            return placed(ast.Name(ALIASES[node.id][0], ast.Load()), node)
        return node

    def visit_Call(self, node: ast.Call) -> ast.expr:
        self.generic_visit(node)
        return constructed(node)[0] if is_constructor(node) else node
