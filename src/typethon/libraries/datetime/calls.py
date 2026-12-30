import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.libraries.datetime.emit import DEFINED, c_name
from typethon.libraries.datetime.table import (
    CONSTRUCTORS,
    FORMAT_DIRECTIVES,
    KEEP,
    METHODS,
    STATICS,
    STRPTIME_DIRECTIVES,
    Param,
    Signature,
)
from typethon.libraries.datetime.type import DATE, DATETIME, TIME, TIMEDELTA, TIMEZONE, TZINFO, ZONEINFO
from typethon.middle.library import ANY_METHOD, CallCheck, Site
from typethon.middle.limits import C_INT, SIGNED, Limit
from typethon.middle.types import FLOAT, INT, JSONV, STR, EnumT, Mode, OptT, Type, UnionT, show
from typethon.middle.version import PYTHON
from typethon.syntax.astutil import placed
from typethon.syntax.expressions import impure, is_none, string_literal
from typethon.syntax.new_nodes import called_method

KIND_TYPES: dict[str, Type | None] = {
    "int": INT,
    "keep": INT,
    "str": STR,
    "date": DATE,
    "time": TIME,
    "datetime": DATETIME,
    "timedelta": TIMEDELTA,
    "number": None,
}
TIMEZONE_KINDS = ("tz", "keeptz")
ZONE_MODES = {"tz": (1, 2), "keeptz": (2, 3)}
LITERAL_FORMATS = {
    "date.strftime": (0, FORMAT_DIRECTIVES),
    "time.strftime": (0, FORMAT_DIRECTIVES),
    "datetime.strftime": (0, FORMAT_DIRECTIVES),
    "datetime.strptime": (1, STRPTIME_DIRECTIVES),
}
LIMITED = ("int", "keep")
LEFT_OUT = "left out"


def unsupported_directive(text: str, allowed: frozenset[str]) -> str | None:
    i = 0
    while i < len(text) - 1:
        if text[i] == "%":
            directive = text[i + 1 : i + (3 if text[i + 1] == "-" else 2)]
            if directive not in allowed:
                return directive
            i += len(directive)
        i += 1
    return None


def default_of(p: Param, at: ast.Call) -> ast.expr | None:
    if p.kind in ("keep", "keeptz"):
        return placed(ast.Constant(KEEP, LEFT_OUT), at)
    return None if p.default is None else placed(ast.parse(p.default, mode="eval").body, at)


def constant(value: int, at: ast.expr) -> ast.expr:
    return placed(ast.Constant(value), at)


def hidden_field(a: ast.expr, name: str) -> ast.expr:
    return placed(ast.Attribute(a, name, ast.Load()), a)


def width(p: Param) -> int:
    return 2 if p.kind in TIMEZONE_KINDS else 1


def left_out(a: ast.expr) -> bool:
    return isinstance(a, ast.Constant) and a.kind == LEFT_OUT


def expanded(site: Site, p: Param, a: ast.expr, op: str) -> list[ast.expr]:
    if p.kind not in TIMEZONE_KINDS:
        return [a]
    if left_out(a):
        return [constant(0, a), constant(0, a)]
    if is_none(a):
        return [constant(0 if p.kind == "tz" else 1, a), constant(0, a)]
    clock = op == "time" or op.startswith("time.")
    return zone_in_branch(site, p, a, op) or zone_read_in_place(site, p, a, clock) or zone_given(site, p, a, clock)


def zone_in_branch(site: Site, p: Param, a: ast.expr, op: str) -> list[ast.expr] | None:
    if not isinstance(a, ast.IfExp) or impure(a.test):
        return None
    branches = (a.body, a.orelse)
    if not any(isinstance(b, ast.Name | ast.Attribute) and not impure(b) for b in branches):
        return None
    chosen, others = (expanded(site, p, b, op) for b in branches)
    tests = (site.read_twice(a.test), a.test)
    return [placed(ast.IfExp(t, x, y), a) for t, x, y in zip(tests, chosen, others, strict=True)]


def zone_given(site: Site, p: Param, a: ast.expr, clock: bool) -> list[ast.expr]:
    zone = site.expr(a, None, Mode.READ)
    parts = zone_parts(site, p, a, zone.inner if isinstance(zone, OptT) else zone, clock)
    if parts is None:
        raise error_at(a, Code.INVALID_ARGUMENT_TYPE, zone_wanted(p, zone, clock))
    if isinstance(zone, OptT) and not reread(site, a):
        message = f"`{p.name}` may be None here, and a zone that may be None is read from a variable"
        raise error_at(a, Code.INVALID_ARGUMENT_TYPE, message, help_only("keep the zone in a variable first"))
    if not isinstance(zone, OptT):
        return parts
    absent = [0 if p.kind == "tz" else 1, 0]
    return [when_given(site, a, constant(k, a), part) for k, part in zip(absent, parts, strict=True)]


def reread(site: Site, a: ast.expr) -> bool:
    return isinstance(a, ast.Name | ast.Attribute) and site.is_place(a) and not impure(a)


def when_given(site: Site, a: ast.expr, absent: ast.expr, part: ast.expr) -> ast.expr:
    test = ast.Compare(site.read_twice(a), [ast.Is()], [placed(ast.Constant(None), a)])
    return placed(ast.IfExp(placed(test, a), absent, part), a)


def zone_parts(site: Site, p: Param, a: ast.expr, zone: Type, clock: bool) -> list[ast.expr] | None:
    fixed, named = ZONE_MODES[p.kind]
    if zone == TIMEZONE:
        return [constant(fixed, a), hidden_field(a, "$offset")]
    if zone == ZONEINFO and not clock:
        return [constant(named, a), hidden_field(a, "$zone")]
    if zone == TZINFO and not clock:
        kind = hidden_field(site.read_twice(a), "$kind")
        return [placed(ast.BinOp(kind, ast.Add(), constant(fixed - 1, a)), a), hidden_field(a, "$value")]
    return None


def zone_read_in_place(site: Site, p: Param, a: ast.expr, clock: bool) -> list[ast.expr] | None:
    if not isinstance(a, ast.Attribute) or a.attr != "tzinfo" or impure(a.value):
        return None
    owner = site.base_type(a.value)
    if owner not in (DATETIME, TIME) or not isinstance(a.ctx, ast.Load) or (clock and owner != TIME):
        return None
    kind = "$tzkind" if p.kind == "tz" else "$tzkept"
    again = site.read_twice(a.value)
    return [called_method(again, kind, [], a), called_method(a.value, "$tzvalue", [], a)]


def zone_wanted(p: Param, zone: Type, clock: bool) -> str:
    names = "a timezone or None" if clock else "a timezone, a ZoneInfo or None"
    return f"`{p.name}` must be {names}, got {show(zone)}"


def require_numbers(kinds: list[Param], types: list[Type], flat: list[ast.expr]) -> None:
    for p, t, a in zip(kinds, types, flat, strict=True):
        if p.kind == "number" and t not in (INT, FLOAT):
            raise error_at(a, Code.INVALID_ARGUMENT_TYPE, f"`{p.name}` must be an int or a float, got {show(t)}")


def literal_format(op: str, flat: list[ast.expr]) -> None:
    if op not in LITERAL_FORMATS:
        return
    index, allowed = LITERAL_FORMATS[op]
    a = flat[index]
    text = string_literal(a)
    bad = None if text is None else unsupported_directive(text, allowed)
    if bad is not None:
        raise error_at(
            a,
            Code.INVALID_FORMAT,
            f"typethon does not support the directive `%{bad}`, whose text differs between platforms",
            help_only("use one of " + " ".join(f"%{c}" for c in sorted(allowed))),
        )


def wanted_type(site: Site, p: Param, a: ast.expr) -> Type | None:
    read = p.kind == "number" and isinstance(a, ast.Name | ast.Attribute | ast.Subscript)
    given = site.base_type(a) if read else INT
    if isinstance(given, EnumT) and given.mixin == "int":
        return INT
    return FLOAT if given == JSONV or isinstance(given, UnionT) else KIND_TYPES.get(p.kind, INT)


def passed(site: Site, e: ast.Call, sig: Signature, op: str, what: str) -> tuple[list[Type], tuple[Limit | None, ...]]:
    site.bind(e, [(p.name, default_of(p, e)) for p in sig.params], what)
    given = site.arguments.get(e, e.args)
    site.arity(e, given, len(sig.params), what)
    flat = [x for p, a in zip(sig.params, given, strict=True) for x in expanded(site, p, a, op)]
    site.arguments[e] = flat
    kinds = [p for p in sig.params for _ in range(width(p))]
    types = site.args(e, [(wanted_type(site, p, a), Mode.READ) for p, a in zip(kinds, flat, strict=True)], what)
    require_numbers(kinds, types, flat)
    literal_format(op, flat)
    limit = C_INT if PYTHON >= 313 and op.endswith(".replace") else SIGNED
    limits = [limit if p.kind in LIMITED and not left_out(a) else None for p, a in zip(kinds, flat, strict=True)]
    return types, tuple(limits)


def written(op: str, count: int) -> str:
    return f"{c_name(op)}({', '.join([*(f'{{{i}}}' for i in range(count)), '{line}'])})"


def delta_written(types: list[Type]) -> str:
    whole = ", ".join("0" if t == FLOAT else f"{{{i}}}" for i, t in enumerate(types))
    real = ", ".join(f"{{{i}}}" if t == FLOAT else "0" for i, t in enumerate(types))
    return f"{c_name('timedelta_f')}(tt_dt_td_sum({whole}), {real}, {{line}})"


def called(sig: Signature, op: str, what: str) -> CallCheck:
    def check(site: Site, e: ast.Call, expected: Type | None) -> Type:
        types, limits = passed(site, e, sig, op, what)
        mixed = op == "timedelta" and FLOAT in types
        site.template(e, delta_written(types) if mixed else written(op, len(types)), limits)
        return sig.result

    return check


def method(sig: Signature, op: str, name: str) -> CallCheck:
    def check(site: Site, e: ast.Call, expected: Type | None) -> Type:
        site.lend_receiver(e)
        types, limits = passed(site, e, sig, op, f"`{name}`")
        if op in DEFINED:
            site.derive(e, op)
        else:
            site.template(e, written(op, len(types) + 1), (None, *limits))
        return sig.result

    return check


def unknown(owner: str) -> CallCheck:
    def check(site: Site, e: ast.Call, expected: Type | None) -> Type:
        assert isinstance(e.func, ast.Attribute)
        message = f"`{owner}` has no method `{e.func.attr}` in typethon"
        raise error_at(e.func, Code.UNRESOLVED_ATTRIBUTE, message)

    return check


def statics(owner: str) -> dict[str, CallCheck]:
    given = {op: called(sig, op, f"`{op}`") for op, sig in STATICS.items()}
    return {op.partition(".")[2]: check for op, check in given.items() if op.partition(".")[0] == owner}


def constructor(name: str) -> CallCheck:
    return called(CONSTRUCTORS[name], name, f"`{name}`")


def methods(owners: list[str]) -> dict[str, CallCheck]:
    return {
        **{op: method(sig, op, op.partition(".")[2]) for op, sig in METHODS.items()},
        **{f"{owner}.{ANY_METHOD}": unknown(owner) for owner in owners},
    }
