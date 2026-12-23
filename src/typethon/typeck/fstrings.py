import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.middle.format_spec import field, wrap_field
from typethon.middle.types import (
    EXCEPTION,
    SCALARS,
    STR,
    EnumT,
    Mode,
    OpaqueT,
    Type,
    UnionT,
    member_help,
    parted,
    printable,
    show,
)
from typethon.syntax.astutil import called_method, placed, source_text
from typethon.typeck.context import CheckContext


def literal_spec(spec: ast.expr | None) -> str:
    if spec is None:
        return ""
    assert isinstance(spec, ast.JoinedStr)
    if not all(isinstance(p, ast.Constant) for p in spec.values):
        raise error_at(spec, Code.INVALID_FORMAT, "a format spec cannot contain `{...}`")
    return "".join(str(p.value) for p in spec.values if isinstance(p, ast.Constant))


def format_by_method(v: ast.FormattedValue, method: str) -> None:
    text = placed(ast.Constant(literal_spec(v.format_spec)), v.format_spec or v)
    wrap_field(v, called_method(v.value, method, [text], v.value))
    v.format_spec = None


class FStrings(CheckContext):
    def infer_JoinedStr(self, e: ast.JoinedStr, expected: Type | None, use: Mode) -> Type:
        for v in e.values:
            if isinstance(v, ast.FormattedValue):
                self.formatted(v)
        return STR

    def formatted(self, v: ast.FormattedValue) -> None:
        if v.conversion not in (-1, ord("s")):
            raise error_at(v, Code.INVALID_FORMAT, "an f-string field takes only the `!s` and `!r` conversions")
        t = self.expr(v.value, None, Mode.READ)
        if isinstance(t, OpaqueT) and t.rules.formatter and v.format_spec is not None and v.conversion == -1:
            format_by_method(v, t.rules.formatter)
            return self.formatted(v)
        spoken = self.enum_text(v.value, t) if v.conversion in (-1, ord("s")) else None
        if spoken is not None:
            wrap_field(v, spoken)
            t = self.expr(spoken, None, Mode.READ)
        if v.conversion == -1 and isinstance(t, EnumT) and self.enums[t.name].prints_value:
            t = self.held_value(v.value, t)
        if v.value in self.lone and parted(t):
            raise error_at(
                v.value,
                Code.INVALID_FORMAT,
                "`%` formats the items of a tuple, not the tuple",
                help_only(
                    f"pass one value per field, as `% (a, b)`, or `% ({source_text(v.value)},)` to show the tuple"
                ),
            )
        spec = v.format_spec
        if t == EXCEPTION and spec is not None:
            raise error_at(
                spec, Code.INVALID_FORMAT, "a caught exception takes no format spec, as CPython's exceptions do not"
            )
        compound = t not in (*SCALARS, EXCEPTION) and not isinstance(t, OpaqueT)
        if compound and not printable(t):
            raise error_at(v.value, Code.INVALID_FORMAT, f"an f-string field cannot show {show(t)}")
        self.reject_distinct_repr(t, v.value, Code.INVALID_FORMAT, "repr" if v.conversion == ord("r") else "str")
        self.require_shown(t, v.value, Code.INVALID_FORMAT)
        if compound and spec is not None and v.conversion != ord("s") and not isinstance(t, EnumT):
            raise error_at(
                spec,
                Code.INVALID_FORMAT,
                f"{show(t)} takes no format spec here, as each of its types reads a spec its own way"
                if isinstance(t, UnionT)
                else f"{show(t)} takes no format spec, as in CPython",
                member_help(t) or help_only("write `!s` to format its text"),
            )
        text = literal_spec(spec)
        try:
            self.formats[v] = field(t, compound or v.conversion == ord("s"), text)
        except ValueError as err:
            raise error_at(v, Code.INVALID_FORMAT, str(err)) from None
