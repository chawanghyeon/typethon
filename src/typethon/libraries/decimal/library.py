import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.libraries.decimal.type import DECIMAL
from typethon.middle.library import CallCheck, Errors, Header, Library, Site, one_argument
from typethon.middle.types import BOOL, FLOAT, INT, STR, Mode, Type
from typethon.syntax.astutil import placed
from typethon.typeck.arguments import no_keywords

DECIMAL_IO = "numbers/decimal_io.h"
ROUNDING = {
    "ROUND_HALF_EVEN": 0,
    "ROUND_HALF_UP": 1,
    "ROUND_HALF_DOWN": 2,
    "ROUND_DOWN": 3,
    "ROUND_UP": 4,
    "ROUND_CEILING": 5,
    "ROUND_FLOOR": 6,
    "ROUND_05UP": 7,
}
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
METHODS: dict[str, tuple[Type, str]] = {
    "normalize": (DECIMAL, "tt_dec_normalize({0}, {line})"),
    "to_integral_value": (DECIMAL, "tt_dec_integral({0}, {line})"),
    "adjusted": (INT, "tt_dec_adjusted({0})"),
    "is_nan": (BOOL, "(({0})->kind >= TT_DEC_NAN)"),
    "is_finite": (BOOL, "(({0})->kind == TT_DEC_FINITE)"),
    "is_infinite": (BOOL, "(({0})->kind == TT_DEC_INF)"),
    "is_zero": (BOOL, "tt_dec_is_zero({0})"),
    "is_signed": (BOOL, "(({0})->sign != 0)"),
}
COUNTS = {"_model_digits": "tt_dec_digit_count({0})", "_model_places": "tt_dec_place_count({0})"}


def make(site: Site, e: ast.Call, expected: Type | None) -> Type:
    no_keywords(e)
    return one_argument(site, e, DECIMAL, MADE, "a str, int, float or Decimal")


def counting(name: str) -> CallCheck:
    def check(site: Site, e: ast.Call, expected: Type | None) -> Type:
        no_keywords(e)
        site.args(e, [(DECIMAL, Mode.READ)], f"`{name}`")
        site.template(e, COUNTS[name])
        return INT

    return check


def method(name: str) -> CallCheck:
    result, c = METHODS[name]

    def check(site: Site, e: ast.Call, expected: Type | None) -> Type:
        site.lend_receiver(e)
        no_keywords(e)
        site.args(e, [], f"`{name}`")
        site.template(e, c)
        return result

    return check


def quantize(site: Site, e: ast.Call, expected: Type | None) -> Type:
    site.lend_receiver(e)
    given = site.keyword_values(e, ["exp", "rounding"], "`quantize`", 2)
    if "exp" not in given:
        raise error_at(e, Code.INVALID_ARGUMENTS, "`quantize` is missing argument `exp`")
    mode = given.get("rounding")
    code = 0
    if mode is not None:
        if not isinstance(mode, ast.Name) or mode.id not in ROUNDING or site.local(mode.id):
            raise error_at(
                mode,
                Code.INVALID_ARGUMENTS,
                "`rounding` must be one of the `ROUND_` names of the decimal module, written out",
                help_only("for example `rounding=ROUND_HALF_UP`"),
            )
        code = ROUNDING[mode.id]
    site.arguments[e] = [given["exp"], placed(ast.Constant(code), e)]
    site.args(e, [(DECIMAL, Mode.READ), (INT, Mode.READ)], "`quantize`")
    site.template(e, "tt_dec_quantize({0}, {1}, {2}, {line})")
    return DECIMAL


LIBRARY = Library(
    name="decimal",
    names=frozenset(("Decimal", *EXCEPTIONS, *ROUNDING)),
    types=(DECIMAL,),
    unchanging=("Decimal",),
    errors=Errors(EXCEPTIONS, after="TimeoutError"),
    functions={"Decimal": make, **{name: counting(name) for name in COUNTS}},
    methods={"Decimal.quantize": quantize, **{f"Decimal.{name}": method(name) for name in METHODS}},
    type_headers={DECIMAL: (DECIMAL_IO,)},
    headers=(
        Header("numbers/decimal.h"),
        Header(DECIMAL_IO, needs=("numbers/decimal.h",)),
        Header("json/decimal_json.h", needs=(DECIMAL_IO, "json/validate.h"), late=True),
    ),
)
