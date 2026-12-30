import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at
from typethon.syntax.expressions import is_number, string_literal

ZONED = "$zoned"


ENDLESS = "allow_inf_nan"


DIGIT_KEYS = ("max_digits", "decimal_places")


LIMITS = (ZONED, ENDLESS, "gt", "ge", "lt", "le", "multiple_of", "min_length", "max_length", *DIGIT_KEYS)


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
