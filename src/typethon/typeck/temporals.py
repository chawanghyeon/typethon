import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.middle.datetimes import (
    ADVICE,
    CONSTRUCTORS,
    FORMAT_DIRECTIVES,
    KEEP,
    METHODS,
    REJECTED,
    STATICS,
    STRPTIME_DIRECTIVES,
    Param,
    Signature,
    c_name,
    class_of,
    zone_read,
)
from typethon.middle.format_spec import wrap_field
from typethon.middle.program import Extern
from typethon.middle.types import (
    DATE,
    DATETIME,
    FLOAT,
    INT,
    STR,
    TIME,
    TIMEDELTA,
    TIMEZONE,
    TZINFO,
    ZONEINFO,
    Mode,
    NamedT,
    OptT,
    Type,
    show,
)
from typethon.syntax.astutil import called_method, impure, placed, string_literal
from typethon.typeck.methods import Methods
from typethon.validate.class_shape import is_none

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
OMITTED = "keep"


def unsupported_directive(text: str, allowed: frozenset[str]) -> str | None:
    i = 0
    while i < len(text) - 1:
        if text[i] == "%":
            if text[i + 1] not in allowed:
                return text[i + 1]
            i += 1
        i += 1
    return None


def default_of(p: Param, at: ast.Call) -> ast.expr | None:
    if p.kind == "keep":
        return placed(ast.Constant(KEEP), at)
    if p.kind == "keeptz":
        return placed(ast.Constant(OMITTED), at)
    return None if p.default is None else placed(ast.parse(p.default, mode="eval").body, at)


def constant(value: int, at: ast.expr) -> ast.expr:
    return placed(ast.Constant(value), at)


def hidden_field(a: ast.expr, name: str) -> ast.expr:
    return placed(ast.Attribute(a, name, ast.Load()), a)


def literal_spec(spec: ast.expr | None) -> str:
    if spec is None:
        return ""
    assert isinstance(spec, ast.JoinedStr)
    if not all(isinstance(p, ast.Constant) for p in spec.values):
        raise error_at(spec, Code.INVALID_FORMAT, "a format spec cannot contain `{...}`")
    return "".join(str(p.value) for p in spec.values if isinstance(p, ast.Constant))


class Temporals(Methods):
    def temporal_owner(self, node: ast.expr) -> str | None:
        if not isinstance(node, ast.Name) or node.id in self.current().vars:
            return None
        return class_of(node.id, self.temporal)

    def temporal_new(self, e: ast.Call, cls: str) -> Type:
        return self.temporal_invoke(e, CONSTRUCTORS[cls], cls, f"`{cls}`")

    def temporal_static(self, e: ast.Call, f: ast.Attribute, cls: str) -> Type:
        key = f"{cls}.{f.attr}"
        if key in REJECTED:
            raise error_at(f, Code.UNRESOLVED_ATTRIBUTE, REJECTED[key], help_only(ADVICE[key]))
        if key not in STATICS:
            raise error_at(f, Code.UNRESOLVED_ATTRIBUTE, f"typethon has no `{cls}.{f.attr}`")
        return self.temporal_invoke(e, STATICS[key], key, f"`{key}`")

    def temporal_method(self, e: ast.Call, f: ast.Attribute, recv: NamedT) -> Type:
        key = f"{recv.name}.{f.attr}"
        if key not in METHODS:
            raise error_at(f, Code.UNRESOLVED_ATTRIBUTE, f"`{show(recv)}` has no method `{f.attr}` in typethon")
        self.receive(f.value, recv, Mode.READ)
        return self.temporal_invoke(e, METHODS[key], key, f"`{f.attr}`")

    def temporal_invoke(self, e: ast.Call, sig: Signature, op: str, what: str) -> Type:
        self.bind(e, [(p.name, default_of(p, e)) for p in sig.params], what)
        given = self.arguments.get(e, e.args)
        self.arity(e, given, len(sig.params), what)
        flat = [x for p, a in zip(sig.params, given, strict=True) for x in self.expanded(p, a, op)]
        self.arguments[e] = flat
        expected: list[tuple[Type | None, Mode]] = [
            (KIND_TYPES.get(p.kind, INT), Mode.READ) for p in sig.params for _ in self.expanded_kinds(p)
        ]
        types = self.args(e, expected, what)
        self.require_numbers(sig, types, flat)
        self.literal_format(op, flat)
        self.calls[e] = Extern(c_name("timedelta_f" if op == "timedelta" and FLOAT in types else op))
        return sig.result

    def expanded_kinds(self, p: Param) -> range:
        return range(2 if p.kind in TIMEZONE_KINDS else 1)

    def expanded(self, p: Param, a: ast.expr, op: str) -> list[ast.expr]:
        if p.kind not in TIMEZONE_KINDS:
            return [a]
        if isinstance(a, ast.Constant) and a.value == OMITTED:
            return [constant(0, a), constant(0, a)]
        if is_none(a):
            return [constant(0 if p.kind == "tz" else 1, a), constant(0, a)]
        clock = op == "time" or op.startswith("time.")
        return self.zone_read_in_place(p, a, clock) or self.zone_given(p, a, clock)

    def zone_given(self, p: Param, a: ast.expr, clock: bool) -> list[ast.expr]:
        zone = self.expr(a, None, Mode.READ)
        fixed, named = ZONE_MODES[p.kind]
        if zone == ZONEINFO and not clock:
            return [constant(named, a), hidden_field(a, "$zone")]
        if zone == TZINFO and not clock:
            kind = hidden_field(self.bindings.copied(a), "$kind")
            shifted = placed(ast.BinOp(kind, ast.Add(), constant(fixed - 1, a)), a)
            return [shifted, hidden_field(a, "$value")]
        if zone != TIMEZONE:
            advice = help_only("test it with `is not None` first") if zone == OptT(TZINFO) and not clock else None
            raise error_at(a, Code.INVALID_ARGUMENT_TYPE, self.zone_wanted(p, zone, clock), advice)
        return [constant(fixed, a), hidden_field(a, "$offset")]

    def zone_read_in_place(self, p: Param, a: ast.expr, clock: bool) -> list[ast.expr] | None:
        if not isinstance(a, ast.Attribute) or a.attr != "tzinfo" or impure(a.value):
            return None
        owner = self.base_type(a.value)
        if not zone_read(a, owner) or (clock and owner != TIME):
            return None
        kind = "$tzkind" if p.kind == "tz" else "$tzkept"
        again = self.bindings.copied(a.value)
        return [called_method(again, kind, [], a), called_method(a.value, "$tzvalue", [], a)]

    def zone_wanted(self, p: Param, zone: Type, clock: bool) -> str:
        names = "a timezone or None" if clock else "a timezone, a ZoneInfo or None"
        return f"`{p.name}` must be {names}, got {show(zone)}"

    def zone_attribute(self, e: ast.Attribute) -> Type:
        if e.attr == "tzinfo":
            return self.rewritten_call(e, called_method(e.value, "$tzinfo", [], e))
        if e.attr != "key" or not isinstance(e.ctx, ast.Load):
            raise error_at(e, Code.UNRESOLVED_ATTRIBUTE, f"a `ZoneInfo` has the read-only field `key`, not `{e.attr}`")
        self.expr(e.value, None, Mode.READ)
        return STR

    def require_numbers(self, sig: Signature, types: list[Type], flat: list[ast.expr]) -> None:
        kinds = [q for q in sig.params for _ in self.expanded_kinds(q)]
        for p, t, a in zip(kinds, types, flat, strict=True):
            if p.kind == "number" and t not in (INT, FLOAT):
                raise error_at(a, Code.INVALID_ARGUMENT_TYPE, f"`{p.name}` must be an int or a float, got {show(t)}")

    def literal_format(self, op: str, flat: list[ast.expr]) -> None:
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

    def temporal_field(self, v: ast.FormattedValue) -> None:
        text = literal_spec(v.format_spec)
        func = placed(ast.Attribute(v.value, "strftime", ast.Load()), v.value)
        wrap_field(v, placed(ast.Call(func, [placed(ast.Constant(text), v.format_spec or v)], []), v.value))
        v.format_spec = None
