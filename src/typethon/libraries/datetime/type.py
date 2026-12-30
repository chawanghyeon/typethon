import ast
from collections.abc import Callable, Mapping
from dataclasses import replace

from typethon.libraries.datetime.bounds import KEYS, SPANS, bound_check
from typethon.middle.types import FLOAT, INT, STR, Bound, JsonRules, OpaqueRules, PythonTwin, Step, TupleT, Type, ValueT

WRITTEN = {
    "date": "tt_dt_text_date(b, sizeof b, *v)",
    "datetime": "tt_dt_json_datetime(b, sizeof b, *v)",
    "time": "tt_dt_json_time(b, sizeof b, v->f0, v->f1, v->f2, v->f3, v->f5, v->f6)",
    "timedelta": "tt_dt_json_duration(b, sizeof b, *v)",
}
ORDER_OPS = {"Lt": "lt", "LtE": "le", "Gt": "gt", "GtE": "ge"}
OUTSIDE = ("the result of `isocalendar()`", "pass its `year`, `week` and `weekday` across as ints")
ZONE_CLASS = "ZoneInfo"
MODULES = {ZONE_CLASS: "zoneinfo"}
PARTS = ", ".join(f"tt_dt_{name}_timedelta_timedelta({{0}}, {{1}}, {{line}})" for name in ("floordiv", "mod"))
PARTED = f"(({{result}}){{{{{PARTS}}}}})"
FITS = {"date": "tt_py_is_date({o})"}


def binary(op: ast.operator, left: Type, right: Type) -> Step | None:
    found = BINARY.get((type(op), getattr(left, "name", ""), getattr(right, "name", "")))
    return None if found is None else (found[1], f"tt_dt_{found[0]}({{0}}, {{1}}, {{line}})")


def unary(op: ast.unaryop) -> Step | None:
    name = UNARY.get(type(op))
    return None if name is None else (TIMEDELTA, f"tt_dt_{name}({{0}}, {{line}})")


def conversions(own: str) -> Callable[[str, tuple[Type, ...]], Step | None]:
    def found(name: str, others: tuple[Type, ...]) -> Step | None:
        t = ORDERED[own]
        if name == "divmod" and (t, others) == (TIMEDELTA, (TIMEDELTA,)):
            return TupleT((INT, TIMEDELTA)), PARTED
        if name in ("min", "max") and others == (t,):
            return t, f"tt_dt_{name}_{own}({{0}}, {{1}}, {{line}})"
        absolute = t == TIMEDELTA and name == "abs" and not others
        return (t, "tt_dt_abs_timedelta({0}, {line})") if absolute else None

    return found


def declared(name: str, fields: str, rules: OpaqueRules) -> ValueT:
    parts = dict.fromkeys(fields.split(), INT)
    header, fits = "time/datetime_python.h", FITS.get(name, "")
    twin = PythonTwin(MODULES.get(name, "datetime"), name, header=header, fits=fits, base=name == "tzinfo")
    crossing = None if rules.outside else twin
    own = replace(rules, c=f"N_{name}", fields=parts, binary=binary, formatter="strftime", twin=crossing)
    return ValueT(name, own)


def zone_check(limits: Mapping[str, Bound | None]) -> str:
    kind = "aware" if limits["zoned"] else "naive"
    told = "have" if limits["zoned"] else "not have"
    fails = f'tt_dt_json_type(e, "timezone_{kind}", loc, node, "Input should {told} timezone info")'
    return f"return {'' if limits['zoned'] else '!'}v->f8 || {fails};"


def compared(name: str) -> OpaqueRules:
    write = f"char b[96]; int k = {WRITTEN[name]}; tt_dt_put_json(out, b, k);"
    if name == "timedelta":
        write = f"if (tt_json_jsonable()) tt_dt_put_seconds(out, *v); else {{ {write} }}"
    checked = (("zoned",), zone_check) if name == "datetime" else ((), None)
    if name in SPANS:
        checked = KEYS, bound_check(name)
    read = f"return tt_dt_read_{name}(node, out, e, loc);"
    return OpaqueRules(
        fallible={op: f"tt_dt_{c}_{name}({{0}}, {{1}}, {{line}})" for op, c in ORDER_OPS.items()},
        conversion=conversions(name),
        json=JsonRules("json/datetime_json.h", *checked, read, write, SPANS.get(name, ())),
    )


ZONED = {"tzinfo": "$tzinfo"}
CLOCK = "hour minute second microsecond fold $aware $offset"
DATE = declared("date", "year month day", compared("date"))
TIME = declared("time", CLOCK, replace(compared("time"), properties=ZONED))
DATETIME = declared(
    "datetime",
    f"year month day {CLOCK} $zone",
    replace(compared("datetime"), properties=ZONED, narrowed={DATE: "{0}.date()"}, above=("date",)),
)
SPAN = replace(compared("timedelta"), falsy=True, summed=True, unary=unary)
TIMEDELTA = declared("timedelta", "days seconds microseconds", SPAN)
TZINFO = declared("tzinfo", "$kind $value", OpaqueRules(ordered=False))
TIMEZONE = declared(
    "timezone", "$offset", OpaqueRules(ordered=False, bases={TZINFO: "(tt_N_tzinfo){{1, {0}.f0}}"}, above=("tzinfo",))
)
ISOCALENDAR = declared("IsoCalendarDate", "year week weekday", OpaqueRules(outside=OUTSIDE, sequence=True))
ZONEINFO = declared(
    ZONE_CLASS,
    "$zone",
    OpaqueRules(
        ordered=False,
        attributes={"key": (STR, "tt_dt_zoneinfo_key({0}, {line})")},
        holds="a `ZoneInfo` has the read-only field `key`",
        bases={TZINFO: "(tt_N_tzinfo){{2, {0}.f0}}"},
        above=("tzinfo",),
    ),
)
ORDERED = {t.name: t for t in (DATE, TIME, DATETIME, TIMEDELTA)}
BINARY: dict[tuple[type[ast.operator], str, str], tuple[str, Type]] = {
    (ast.Add, "date", "timedelta"): ("add_date_timedelta", DATE),
    (ast.Add, "timedelta", "date"): ("add_timedelta_date", DATE),
    (ast.Sub, "date", "timedelta"): ("sub_date_timedelta", DATE),
    (ast.Sub, "date", "date"): ("sub_date_date", TIMEDELTA),
    (ast.Add, "datetime", "timedelta"): ("add_datetime_timedelta", DATETIME),
    (ast.Add, "timedelta", "datetime"): ("add_timedelta_datetime", DATETIME),
    (ast.Sub, "datetime", "timedelta"): ("sub_datetime_timedelta", DATETIME),
    (ast.Sub, "datetime", "datetime"): ("sub_datetime_datetime", TIMEDELTA),
    (ast.Add, "timedelta", "timedelta"): ("add_timedelta_timedelta", TIMEDELTA),
    (ast.Sub, "timedelta", "timedelta"): ("sub_timedelta_timedelta", TIMEDELTA),
    (ast.Mult, "timedelta", "int"): ("mul_timedelta_int", TIMEDELTA),
    (ast.Mult, "int", "timedelta"): ("mul_int_timedelta", TIMEDELTA),
    (ast.Mult, "timedelta", "float"): ("mul_timedelta_float", TIMEDELTA),
    (ast.Mult, "float", "timedelta"): ("mul_float_timedelta", TIMEDELTA),
    (ast.Div, "timedelta", "timedelta"): ("truediv_timedelta_timedelta", FLOAT),
    (ast.Div, "timedelta", "int"): ("truediv_timedelta_int", TIMEDELTA),
    (ast.Div, "timedelta", "float"): ("truediv_timedelta_float", TIMEDELTA),
    (ast.FloorDiv, "timedelta", "timedelta"): ("floordiv_timedelta_timedelta", INT),
    (ast.FloorDiv, "timedelta", "int"): ("floordiv_timedelta_int", TIMEDELTA),
    (ast.Mod, "timedelta", "timedelta"): ("mod_timedelta_timedelta", TIMEDELTA),
}
UNARY: dict[type[ast.unaryop], str] = {ast.USub: "neg_timedelta", ast.UAdd: "pos_timedelta"}
