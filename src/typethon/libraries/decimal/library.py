import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.libraries.decimal.contexts import (
    CONTEXT,
    DECIMAL_CONTEXT,
    HELD,
    MODULE,
    NATIVES,
    PROVIDED,
    ROUNDING,
    lower_contexts,
)
from typethon.libraries.decimal.type import DECIMAL
from typethon.middle.library import CallCheck, Errors, Header, Library, Phase, Site, Stage, one_argument
from typethon.middle.types import BOOL, COPY_PARTS, FLOAT, INT, STR, ClassRules, Mode, Type
from typethon.syntax.expressions import is_none, string_literal
from typethon.typeck.arguments import no_keywords

DECIMAL_IO = "numbers/decimal_io.h"
EXCEPTIONS = {
    "DecimalException": ("ArithmeticError",),
    "InvalidOperation": ("DecimalException",),
    "DivisionByZero": ("ZeroDivisionError", "DecimalException"),
    "Overflow": ("DecimalException",),
}
MADE: dict[Type, str] = {
    STR: "tt_dec_from_str({0}, {line})",
    INT: "tt_dec_from_int({0})",
    FLOAT: "tt_dec_from_float({0})",
    DECIMAL: "tt_copy_Decimal({0})",
}
METHODS: dict[str, tuple[Type, str] | tuple[Type, str, Type]] = {
    "normalize": (DECIMAL, "tt_dec_normalize({0}, {line})"),
    "sqrt": (DECIMAL, "tt_dec_sqrt({0}, {line})"),
    "scaleb": (DECIMAL, "tt_dec_scaleb({0}, {1}, {line})", INT),
    "adjusted": (INT, "tt_dec_adjusted({0})"),
    "is_nan": (BOOL, "(({0})->kind >= TT_DEC_NAN)"),
    "is_finite": (BOOL, "(({0})->kind == TT_DEC_FINITE)"),
    "is_infinite": (BOOL, "(({0})->kind == TT_DEC_INF)"),
    "is_zero": (BOOL, "tt_dec_is_zero({0})"),
    "is_signed": (BOOL, "(({0})->sign != 0)"),
}
ROUNDED: dict[str, tuple[tuple[str, ...], str, str]] = {
    "quantize": (
        ("exp",),
        "tt_dec_quantize({0}, {1}, TT_DEC_MODE, {line})",
        "tt_dec_quantize_by({0}, {1}, {2}, {line})",
    ),
    "to_integral_value": ((), "tt_dec_integral({0}, TT_DEC_MODE, {line})", "tt_dec_integral_by({0}, {1}, {line})"),
}
COUNTS = {"_model_digits": "tt_dec_digit_count({0})", "_model_places": "tt_dec_place_count({0})"}


def make(site: Site, e: ast.Call, expected: Type | None) -> Type:
    no_keywords(e)
    if not e.args:
        site.template(e, "tt_dec_from_int(0)")
        return DECIMAL
    return one_argument(site, e, DECIMAL, MADE, "a str, int, float or Decimal")


def counting(name: str) -> CallCheck:
    def check(site: Site, e: ast.Call, expected: Type | None) -> Type:
        no_keywords(e)
        site.args(e, [(DECIMAL, Mode.READ)], f"`{name}`")
        site.template(e, COUNTS[name])
        return INT

    return check


def method(name: str) -> CallCheck:
    result, c, *taken = METHODS[name]

    def check(site: Site, e: ast.Call, expected: Type | None) -> Type:
        site.lend_receiver(e)
        no_keywords(e)
        site.args(e, [(t, Mode.READ) for t in taken], f"`{name}`")
        site.template(e, c)
        return result

    return check


def known_rounding(mode: ast.expr) -> None:
    text = string_literal(mode)
    if text is not None and text not in ROUNDING:
        raise error_at(
            mode,
            Code.INVALID_ARGUMENTS,
            "`rounding` must be one of the `ROUND_` names of the decimal module",
            help_only("for example `rounding=ROUND_HALF_UP`"),
        )


def rounded(name: str) -> CallCheck:
    needed, plain, chosen = ROUNDED[name]

    def check(site: Site, e: ast.Call, expected: Type | None) -> Type:
        site.lend_receiver(e)
        given = site.keyword_values(e, [*needed, "rounding"], f"`{name}`", len(needed) + 1)
        for part in needed:
            if part not in given:
                raise error_at(e, Code.INVALID_ARGUMENTS, f"`{name}` is missing argument `{part}`")
        mode = given.get("rounding")
        modes = [] if mode is None or is_none(mode) else [mode]
        for written in modes:
            known_rounding(written)
        site.arguments[e] = [*(given[part] for part in needed), *modes]
        kinds = [*(DECIMAL for _ in needed), *(STR for _ in modes)]
        site.args(e, [(kind, Mode.READ) for kind in kinds], f"`{name}`")
        site.template(e, chosen if modes else plain)
        return DECIMAL

    return check


LIBRARY = Library(
    name=MODULE,
    names=frozenset(("Decimal", *EXCEPTIONS, *ROUNDING)),
    types=(DECIMAL,),
    unchanging=("Decimal",),
    errors=Errors(EXCEPTIONS, after="TimeoutError", homes=dict.fromkeys(EXCEPTIONS, "decimal")),
    functions={"Decimal": make, **{name: counting(name) for name in COUNTS}},
    methods={
        **{f"Decimal.{name}": method(name) for name in METHODS},
        **{f"Decimal.{name}": rounded(name) for name in ROUNDED},
    },
    natives=NATIVES,
    hidden={"$decimal_context": HELD},
    class_rules={CONTEXT: ClassRules(handle=True, uncopied=COPY_PARTS)},
    rewritten={MODULE: PROVIDED},
    type_headers={DECIMAL: (DECIMAL_IO,), HELD: (DECIMAL_CONTEXT,)},
    headers=(
        Header("numbers/decimal.h"),
        Header(DECIMAL_IO, needs=("numbers/decimal.h",), unicode=frozenset(("int",))),
        Header(DECIMAL_CONTEXT, needs=(DECIMAL_IO,)),
        Header("json/decimal_json.h", needs=(DECIMAL_IO, "json/validate.h"), late=True),
    ),
    stages=(Stage(Phase.DECORATED, lambda tree, given: lower_contexts(tree, given.errors)),),
    pure=("Decimal",),
    writes=("_decimal_*",),
)
