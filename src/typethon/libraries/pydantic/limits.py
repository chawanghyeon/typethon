import ast
import json
from collections.abc import Mapping
from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at
from typethon.libraries.json.crossing import Constraints, LimitedT
from typethon.middle.types import Bound
from typethon.syntax.expressions import is_number, named, string_literal
from typethon.syntax.names import names_within

ZONED = "$zoned"
ENDLESS = "allow_inf_nan"
DIGIT_KEYS = ("max_digits", "decimal_places")
LIMITS = (ZONED, ENDLESS, "gt", "ge", "lt", "le", "multiple_of", "min_length", "max_length", *DIGIT_KEYS)
LIMITED = "$limited_"
Limit = Bound | str
KINDS = frozenset(("gt", "ge", "lt", "le", "multiple_of"))
OBJECTS = (Decimal, date, timedelta)
MAKERS: dict[str, type[Decimal | date | timedelta]] = {"Decimal": Decimal, "date": date, "timedelta": timedelta}


class Unchanging(frozenset[str]):
    def __contains__(self, name: object) -> bool:
        return super().__contains__(name) or is_limited(name)


def expression(text: str) -> ast.expr:
    return ast.parse(text, mode="eval").body


def made_bound(e: ast.expr) -> Decimal | date | timedelta | None:
    if not isinstance(e, ast.Call) or not named(e.func, tuple(MAKERS)):
        return None
    assert isinstance(e.func, ast.Name)
    try:
        args = [ast.literal_eval(a) for a in e.args]
        given = {kw.arg: ast.literal_eval(kw.value) for kw in e.keywords if kw.arg is not None}
        found = MAKERS[e.func.id](*args, **given)
    except (ValueError, TypeError, ArithmeticError):
        return None
    return None if isinstance(found, Decimal) and not found.is_finite() else found


def is_bound(e: ast.expr) -> bool:
    return made_bound(e) is not None


def as_float(limit: Bound) -> float:
    assert isinstance(limit, int | float)
    return float(limit)


def bound_source(value: Bound) -> str:
    return repr(value).removeprefix("datetime.")


def is_limited(name: object) -> bool:
    return isinstance(name, str) and name.startswith(LIMITED)


def limited_name(base: str, limits: Mapping[str, Limit]) -> str:
    held = {key: bound_source(value) if isinstance(value, OBJECTS) else value for key, value in limits.items()}
    return LIMITED + json.dumps([base, held, [key for key in held if held[key] != limits[key]]]).encode().hex()


def base_and_limits(name: str) -> tuple[str, dict[str, Limit]]:
    base, limits, made = json.loads(bytes.fromhex(name.removeprefix(LIMITED)))
    return base, limits | {key: found for key in made if (found := made_bound(expression(limits[key]))) is not None}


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


def limit_settings(values: dict[str, ast.expr]) -> dict[str, Bound]:
    limits: dict[str, Bound] = {}
    for key in LIMITS:
        value = values.get(key)
        if value is None:
            continue
        number = value.value if isinstance(value, ast.Constant) else None
        if key == ENDLESS and isinstance(number, bool | int):
            limits |= {} if number else {key: 0}
            continue
        made = made_bound(value) if key in KINDS else None
        if made is not None:
            limits[key] = made
            continue
        if not is_number(number):
            message = f"`{key}` is a number literal or a module constant, known at compile time"
            if key in KINDS:
                message += ", or a `Decimal`, a `date` or a `timedelta` made of them"
            raise error_at(value, Code.INVALID_ARGUMENT_TYPE, message)
        limits[key] = number
    return limits
