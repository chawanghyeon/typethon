import ast
import re
import sys
from dataclasses import dataclass

from typethon.middle.types import EXCEPTION, FLOAT, STR, OpaqueT, Type
from typethon.syntax.new_nodes import called

SPEC = re.compile(
    r"(?:(?P<fill>.)?(?P<align>[<>=^]))?(?P<sign>[-+ ])?(?P<z>z)?(?P<alt>#)?(?P<zero>0)?(?P<width>\d+)?"
    r"(?P<group>[,_])?(?:\.(?P<prec>\d+))?(?P<type>[bcdeEfFgGnosxX%])?",
    re.DOTALL,
)
INT_TYPES = frozenset("bcdoxX")
FLOAT_TYPES = frozenset("eEfFgG%")
FLOAT_PRECISION_LIMIT = 2**31 - 1 - 1024


@dataclass(frozen=True)
class Spec:
    fill: str
    align: str
    sign: str
    alt: bool
    width: int
    group: str
    prec: int
    type: str
    zeros: bool = False


@dataclass(frozen=True)
class FormatField:
    kind: str
    spec: Spec | None


OPAQUE = "opaque"
AS_IS = FormatField("str", None)


def field(t: Type, converted: bool, text: str) -> FormatField:
    if isinstance(t, OpaqueT) and not converted:
        return FormatField(OPAQUE, opaque_spec(t, text) if text else None)
    kind = "str" if converted or t in (STR, EXCEPTION) else "float" if t == FLOAT else "int"
    return FormatField(kind, parse(text, kind) if text else None)


def parse(text: str, kind: str) -> Spec:
    m = SPEC.fullmatch(text)
    if m is None:
        raise ValueError(f"invalid format specifier `{text}`")
    g = m.groupdict()
    ty = g["type"] or ""
    check_parts(g, kind, ty)
    numeric = kind != "str"
    fill = g["fill"] or ("0" if g["zero"] else " ")
    align = g["align"] or ("=" if g["zero"] and numeric else ">" if numeric else "<")
    if align == "=" and ty == "c":
        align = ">"
    if g["group"] and fill == "0" and align == "=":
        raise ValueError("zero padding together with `,` or `_` is not supported")
    prec = int(g["prec"]) if g["prec"] is not None else -1
    zeros = g["zero"] is not None and g["align"] is None
    return Spec(fill, align, g["sign"] or "-", bool(g["alt"]), int(g["width"] or 0), g["group"] or "", prec, ty, zeros)


def opaque_spec(t: OpaqueT, text: str) -> Spec:
    if t.rules.shown is None:
        raise ValueError(f"unsupported format string passed to {t.name}.__format__")
    spec = parse(text, OPAQUE)
    if spec.type in INT_TYPES or spec.type == "s":
        raise ValueError(f"Unknown format code '{spec.type}' for object of type '{t.rules.qualified}'")
    return spec


def check_parts(g: dict[str, str | None], kind: str, ty: str) -> None:
    check_sizes(g, kind, ty)
    if g["z"] or ty == "n":
        raise ValueError("the `z` option and the `n` type are not supported")
    if kind == "str":
        check_str(g, ty)
    elif kind == "float" and ty in INT_TYPES:
        raise ValueError(f"Unknown format code '{ty}' for object of type 'float'")
    elif kind == "int" and ty == "s":
        raise ValueError("Unknown format code 's' for object of type 'int'")
    elif kind == "int" and ty in INT_TYPES | {""} and g["prec"] is not None:
        raise ValueError("Precision not allowed in integer format specifier")
    if kind == "float" and ty == "s":
        raise ValueError("Unknown format code 's' for object of type 'float'")
    if ty == "c":
        check_char(g)
    if g["group"] == "," and ty in frozenset("bcoxX"):
        raise ValueError(f"Cannot specify ',' with '{ty}'.")


def check_char(g: dict[str, str | None]) -> None:
    if g["sign"]:
        raise ValueError("Sign not allowed with integer format specifier 'c'")
    if g["alt"]:
        raise ValueError("Alternate form (#) not allowed with integer format specifier 'c'")
    if g["group"] == "_":
        raise ValueError("Cannot specify '_' with 'c'.")


def check_str(g: dict[str, str | None], ty: str) -> None:
    if ty not in ("", "s"):
        raise ValueError(f"Unknown format code '{ty}' for object of type 'str'")
    if g["sign"]:
        raise ValueError("Sign not allowed in string format specifier")
    if g["alt"]:
        raise ValueError("Alternate form (#) not allowed in string format specifier")
    if g["align"] == "=":
        raise ValueError("'=' alignment not allowed in string format specifier")
    if g["group"]:
        raise ValueError(f"Cannot specify '{g['group']}' with 's'.")


def check_sizes(g: dict[str, str | None], kind: str, ty: str) -> None:
    if any(int(g[part] or 0) > sys.maxsize for part in ("width", "prec")):
        raise ValueError("Too many decimal digits in format string")
    if (kind == "float" or ty in FLOAT_TYPES) and int(g["prec"] or 0) > FLOAT_PRECISION_LIMIT:
        raise ValueError("precision too big")


GIVEN, SIZES_FIRST = "given_steps", "sizes_first"


def given_field(v: ast.FormattedValue, steps: int) -> ast.FormattedValue:
    vars(v)[GIVEN] = steps
    return v


def given_after_sizes(v: ast.FormattedValue) -> ast.FormattedValue:
    spec = v.format_spec
    for size in spec.values if isinstance(spec, ast.JoinedStr) else []:
        if isinstance(size, ast.FormattedValue):
            given_field(size, int(isinstance(size.value, ast.Call)))
    vars(v)[SIZES_FIRST] = True
    return given_field(v, 0)


def wrap_field(v: ast.FormattedValue, made: ast.expr) -> None:
    v.value = made
    if GIVEN in vars(v):
        vars(v)[GIVEN] += 1


def written_repr(v: ast.FormattedValue) -> None:
    if v.conversion == ord("r"):
        wrap_field(v, called("repr", [v.value], v.value))
        v.conversion = -1


def inside(e: ast.expr) -> ast.expr | None:
    if isinstance(e, ast.Call):
        return e.func.value if isinstance(e.func, ast.Attribute) else e.args[0] if e.args else None
    return e.value if isinstance(e, ast.Attribute | ast.Subscript) else None


def given_arguments(v: ast.expr) -> list[ast.expr]:
    steps = vars(v).get(GIVEN)
    if steps is None or not isinstance(v, ast.FormattedValue):
        return []
    root = v.value
    specs: list[ast.JoinedStr] = []
    for _ in range(steps):
        held = inside(root) or root
        beside = [a for a in root.args if a is not held] if isinstance(root, ast.Call) else []
        specs += [a for a in beside if isinstance(a, ast.JoinedStr)]
        root = held
    sizes = [given for spec in specs for part in spec.values for given in given_arguments(part)]
    return [*sizes, root] if SIZES_FIRST in vars(v) else [root, *sizes]
