import ast
from collections.abc import Callable
from dataclasses import dataclass

from typethon.middle.types import (
    DATE,
    DATETIME,
    FLOAT,
    INT,
    ISOCALENDAR,
    STR,
    TEMPORALS,
    TIME,
    TIMEDELTA,
    TIMEZONE,
    TZINFO,
    ZONEINFO,
    NamedT,
    OptT,
    Type,
    temporal,
)
from typethon.syntax.astutil import placed, write_as
from typethon.syntax.walk import Transformer

CLASS_NAMES = ("date", "datetime", "time", "timedelta", "timezone")
MODULE_EXPORTS = frozenset((*CLASS_NAMES, "UTC"))
ZONE_CLASS = "ZoneInfo"
ZONE_ERROR = "ZoneInfoNotFoundError"
EXPORTS = frozenset((*MODULE_EXPORTS, ZONE_CLASS))
TEMPORAL_IMPORTS = {("datetime", name) for name in MODULE_EXPORTS} | {
    ("zoneinfo", ZONE_CLASS),
    ("zoneinfo", ZONE_ERROR),
}
MODULE_PREFIX = "datetime."
CONSTANTS = {
    ("date", "min"),
    ("date", "max"),
    ("datetime", "min"),
    ("datetime", "max"),
    ("time", "min"),
    ("time", "max"),
    ("timedelta", "min"),
    ("timedelta", "max"),
    ("timedelta", "resolution"),
    ("timezone", "utc"),
}
KEEP = -(2**62)
ZONE_PARTS = ("tzkind", "tzkept", "tzvalue")
FORMAT_DIRECTIVES = frozenset("aAwuWUdebBhmyYHIpMSfjzZGVcxXDTRFnt%")
STRPTIME_DIRECTIVES = frozenset("YymdHIMSjpbBaAfz%")


@dataclass(frozen=True)
class Param:
    name: str
    kind: str
    default: str | None = None


def params(spec: str) -> tuple[Param, ...]:
    found = []
    for part in spec.split():
        head, _, default = part.partition("=")
        name, _, kind = head.partition(":")
        found.append(Param(name, kind, default or None))
    return tuple(found)


@dataclass(frozen=True)
class Signature:
    params: tuple[Param, ...]
    result: Type


def signatures(table: dict[str, tuple[str, Type]]) -> dict[str, Signature]:
    return {name: Signature(params(spec), result) for name, (spec, result) in table.items()}


DATE_ARGS = "year:int month:int day:int"
CLOCK_ARGS = "hour:int=0 minute:int=0 second:int=0 microsecond:int=0 tzinfo:tz=None fold:int=0"
KEPT_DATE = "year:keep month:keep day:keep"
KEPT_CLOCK = "hour:keep minute:keep second:keep microsecond:keep tzinfo:keeptz fold:keep"
DELTA_ARGS = " ".join(f"{n}:number=0" for n in "days seconds microseconds milliseconds minutes hours weeks".split())

CONSTRUCTORS = signatures(
    {
        "date": (DATE_ARGS, DATE),
        "time": (CLOCK_ARGS, TIME),
        "datetime": (f"{DATE_ARGS} {CLOCK_ARGS}", DATETIME),
        "timedelta": (DELTA_ARGS, TIMEDELTA),
        "timezone": ("offset:timedelta", TIMEZONE),
        ZONE_CLASS: ("key:str", ZONEINFO),
    }
)

STATICS = signatures(
    {
        "date.today": ("", DATE),
        "date.fromisoformat": ("date_string:str", DATE),
        "date.fromordinal": ("n:int", DATE),
        "date.fromtimestamp": ("timestamp:number", DATE),
        "date.fromisocalendar": ("year:int week:int day:int", DATE),
        "datetime.now": ("tz:tz=None", DATETIME),
        "datetime.today": ("", DATETIME),
        "datetime.fromisoformat": ("date_string:str", DATETIME),
        "datetime.fromtimestamp": ("timestamp:number tz:tz=None", DATETIME),
        "datetime.fromordinal": ("n:int", DATETIME),
        "datetime.strptime": ("date_string:str format:str", DATETIME),
        "datetime.combine": ("date:date time:time tzinfo:keeptz", DATETIME),
        "time.fromisoformat": ("time_string:str", TIME),
        **{f"{name}.{attr}": ("", TEMPORALS[name]) for name, attr in CONSTANTS},
    }
)

REJECTED = {
    "datetime.utcnow": (
        "`datetime.utcnow()` returns a datetime without a time zone, which CPython deprecates since 3.12"
    ),
    "datetime.utcfromtimestamp": "`datetime.utcfromtimestamp()` returns a datetime without a time zone",
}
ADVICE = {
    "datetime.utcnow": "write `datetime.now(timezone.utc)`",
    "datetime.utcfromtimestamp": "write `datetime.fromtimestamp(ts, timezone.utc)`",
}

METHODS = signatures(
    {
        "date.weekday": ("", INT),
        "date.isoweekday": ("", INT),
        "date.isocalendar": ("", ISOCALENDAR),
        "date.toordinal": ("", INT),
        "date.isoformat": ("", STR),
        "date.replace": (KEPT_DATE, DATE),
        "date.strftime": ("format:str", STR),
        "datetime.weekday": ("", INT),
        "datetime.isoweekday": ("", INT),
        "datetime.isocalendar": ("", ISOCALENDAR),
        "datetime.toordinal": ("", INT),
        "datetime.isoformat": ("sep:str='T' timespec:str='auto'", STR),
        "datetime.strftime": ("format:str", STR),
        "datetime.replace": (f"{KEPT_DATE} {KEPT_CLOCK}", DATETIME),
        "datetime.date": ("", DATE),
        "datetime.time": ("", TIME),
        "datetime.timestamp": ("", FLOAT),
        "datetime.astimezone": ("tz:tz=None", DATETIME),
        **{f"{name}.$tzinfo": ("", OptT(TZINFO)) for name in ("datetime", "time")},
        **{f"{name}.${part}": ("", INT) for name in ("datetime", "time") for part in ZONE_PARTS},
        "datetime.utcoffset": ("", OptT(TIMEDELTA)),
        "datetime.dst": ("", OptT(TIMEDELTA)),
        "datetime.tzname": ("", OptT(STR)),
        "time.isoformat": ("timespec:str='auto'", STR),
        "time.strftime": ("format:str", STR),
        "time.replace": (KEPT_CLOCK, TIME),
        "timedelta.total_seconds": ("", FLOAT),
    }
)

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
ORDER_OPS = {"Lt": "lt", "LtE": "le", "Gt": "gt", "GtE": "ge"}
ORDERED_NAMES = frozenset(("date", "time", "datetime", "timedelta"))


def zone_read(e: ast.AST, owner: Type) -> bool:
    read = isinstance(e, ast.Attribute) and e.attr == "tzinfo" and isinstance(e.ctx, ast.Load)
    return read and owner in (DATETIME, TIME)


def kind_of(t: Type) -> str:
    return t.name if isinstance(t, NamedT) else getattr(t, "name", "")


def binary(op: ast.operator, left: Type, right: Type) -> tuple[str, Type] | None:
    return BINARY.get((type(op), kind_of(left), kind_of(right)))


def unary(op: ast.unaryop, t: Type) -> tuple[str, Type] | None:
    name = UNARY.get(type(op))
    return None if t != TIMEDELTA or name is None else (name, TIMEDELTA)


def ordering(op: str, t: Type) -> str | None:
    return f"{ORDER_OPS[op]}_{t.name}" if op in ORDER_OPS and temporal(t) and kind_of(t) in ORDERED_NAMES else None


def c_name(op: str) -> str:
    return f"tt_dt_{op.replace('.', '_').replace('$', '')}"


def class_of(name: str, imported: frozenset[str]) -> str | None:
    base = name.removeprefix(MODULE_PREFIX)
    if name == ZONE_CLASS:
        return name if name in imported else None
    if base in CLASS_NAMES and (name != base or base in imported):
        return base
    return None


class Rewriter(Transformer):
    def __init__(self, module: bool, imported: frozenset[str]) -> None:
        self.module = module
        self.imported = imported

    def named(self, node: ast.expr) -> str | None:
        return class_of(node.id, self.imported) if isinstance(node, ast.Name) else None

    def static_call(self, owner: str, attr: str, node: ast.AST) -> ast.Call:
        func = placed(ast.Attribute(placed(ast.Name(owner, ast.Load()), node), attr, ast.Load()), node)
        call = placed(ast.Call(func, [], []), node)
        write_as(call, node)
        return call

    def visit_Name(self, node: ast.Name) -> ast.expr:
        if node.id == "UTC" and "UTC" in self.imported and isinstance(node.ctx, ast.Load):
            return self.static_call(f"{MODULE_PREFIX}timezone", "utc", node)
        return node

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        self.generic_visit(node)
        value = node.value
        if self.module and isinstance(value, ast.Name) and value.id == "datetime" and node.attr in MODULE_EXPORTS:
            if node.attr == "UTC":
                return self.static_call(f"{MODULE_PREFIX}timezone", "utc", node)
            return placed(ast.Name(f"{MODULE_PREFIX}{node.attr}", node.ctx), node)
        owner = self.named(value)
        if owner is not None and (owner, node.attr) in CONSTANTS and isinstance(node.ctx, ast.Load):
            return self.static_call(value.id if isinstance(value, ast.Name) else owner, node.attr, node)
        return node


def normalize(tree: ast.Module, module: bool, imported: frozenset[str]) -> None:
    if not module and not imported:
        return
    Rewriter(module, imported).visit(tree)
    ast.fix_missing_locations(tree)


JSON_TEMPORALS = (DATE, TIME, DATETIME, TIMEDELTA)
WRITTEN = {
    "date": "tt_dt_text_date(b, sizeof b, *v)",
    "datetime": "tt_dt_json_datetime(b, sizeof b, *v)",
    "time": "tt_dt_json_time(b, sizeof b, v->f0, v->f1, v->f2, v->f3, v->f5, v->f6)",
    "timedelta": "tt_dt_json_duration(b, sizeof b, *v)",
}


def optional_definitions(ctype: Callable[[Type], str], mangle: Callable[[Type], str]) -> list[str]:
    delta, text, zone = (ctype(OptT(t)) for t in (TIMEDELTA, STR, TZINFO))
    some_delta, some_text, some_zone = (f"tt_some_{mangle(OptT(t))}" for t in (TIMEDELTA, STR, TZINFO))
    return [
        *(
            f"static {zone} tt_dt_{name}_tzinfo(tt_N_{name} a, int line) {{\n"
            f"    int64_t kind = tt_dt_{name}_tzkind(a, line);\n"
            f"    if (!kind) return ({zone}){{0}};\n"
            f"    return {some_zone}((tt_N_tzinfo){{kind, tt_dt_{name}_tzvalue(a, line)}});\n}}"
            for name in ("datetime", "time")
        ),
        f"static {delta} tt_dt_datetime_utcoffset(tt_N_datetime a, int line) {{\n"
        f"    return a.f8 ? {some_delta}(tt_dt_td_wide(a.f9, line)) : ({delta}){{0}};\n}}",
        f"static {delta} tt_dt_datetime_dst(tt_N_datetime a, int line) {{\n"
        f"    if (!a.f10 || tt_zi_local(tt_zi_zone(a.f10))) return ({delta}){{0}};\n"
        f"    return {some_delta}(tt_dt_td_wide(tt_dt_tti(&a, a.f7)->dstoff * TT_DT_US_SEC, line));\n}}",
        f"static {text} tt_dt_datetime_tzname(tt_N_datetime a, int line) {{\n"
        "    char b[64];\n"
        "    const char *name = a.f10 ? tt_dt_tti(&a, a.f7)->abbr : b;\n"
        f"    if (!a.f8) return ({text}){{0}};\n"
        "    if (!a.f10) tt_dt_text_timezone(b, sizeof b, (tt_N_timezone){a.f9});\n"
        f"    return {some_text}(tt_str_new(name, (int64_t)strlen(name)));\n}}",
    ]
