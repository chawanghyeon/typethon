import ast
import json
from collections.abc import Mapping
from dataclasses import replace

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at
from typethon.libraries.json.crossing import Constraints, LimitedT
from typethon.syntax.expressions import is_number, string_literal
from typethon.syntax.names import names_within

ZONED = "$zoned"
ENDLESS = "allow_inf_nan"
DIGIT_KEYS = ("max_digits", "decimal_places")
LIMITS = (ZONED, ENDLESS, "gt", "ge", "lt", "le", "multiple_of", "min_length", "max_length", *DIGIT_KEYS)
LIMITED = "$limited_"
Limit = int | float | str


class Unchanging(frozenset[str]):
    def __contains__(self, name: object) -> bool:
        return super().__contains__(name) or is_limited(name)


def is_limited(name: object) -> bool:
    return isinstance(name, str) and name.startswith(LIMITED)


def limited_name(base: str, limits: Mapping[str, Limit]) -> str:
    return LIMITED + json.dumps([base, dict(limits)]).encode().hex()


def base_and_limits(name: str) -> tuple[str, dict[str, Limit]]:
    base, limits = json.loads(bytes.fromhex(name.removeprefix(LIMITED)))
    return base, limits


def limited_type(name: str) -> LimitedT:
    base, limits = base_and_limits(name)
    checks = Constraints(allow_inf_nan=False) if limits.pop(ENDLESS, None) is not None else Constraints()
    for key, value in limits.items():
        checks = replace(checks, **{key: value})
    return LimitedT(base, name, checks)


def limited_names(tree: ast.AST) -> set[str]:
    return {n.id for n in names_within(tree) if is_limited(n.id)}


def text_setting(values: dict[str, ast.expr], key: str) -> str | None:
    value = values.get(key)
    if value is None:
        return None
    text = string_literal(value)
    if text is None:
        message = f"`{key}` is a string literal or a module constant, known when the program is compiled"
        raise error_at(value, Code.INVALID_ARGUMENT_TYPE, message)
    return text


def limit_settings(values: dict[str, ast.expr]) -> dict[str, int | float]:
    limits: dict[str, int | float] = {}
    for key in LIMITS:
        value = values.get(key)
        if value is None:
            continue
        number = value.value if isinstance(value, ast.Constant) else None
        if key == ENDLESS and isinstance(number, bool | int):
            limits |= {} if number else {key: 0}
            continue
        if not is_number(number):
            message = f"`{key}` is a number literal or a module constant, known at compile time"
            raise error_at(value, Code.INVALID_ARGUMENT_TYPE, message)
        limits[key] = number
    return limits
