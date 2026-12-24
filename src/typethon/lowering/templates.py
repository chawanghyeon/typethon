import ast
import re
import string
from collections.abc import Callable

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.middle.format_spec import given_field
from typethon.syntax.astutil import keyword_values, placed, sole_argument, starred
from typethon.syntax.walk import Transformer

FIELD_PATH = re.compile(r"\.([^.\[]+)|\[([^\]]+)\]")
PRINTF = re.compile(
    r"%(?:\((?P<key>[^)]*)\))?(?P<flags>[-+ #0]*)(?P<width>\*|\d+)?(?:\.(?P<prec>\*|\d*))?[hlL]?(?P<type>.?)",
    re.DOTALL,
)
PRINTF_TYPES = "diouxXeEfFgGcrsa%"
ORDER_HELP = "store each argument in a variable first, or write an f-string"
SLOT = ast.Constant("")
Field = Callable[[str, str, str | None], ast.FormattedValue]


def piece(text: str, node: ast.AST) -> ast.Constant:
    return placed(ast.Constant(text), node)


def field_of(value: ast.expr, conversion: int, spec: ast.expr | None, node: ast.AST) -> ast.FormattedValue:
    return placed(ast.FormattedValue(value, conversion, spec), node)


def shown(value: ast.expr, conversion: int, spec: str, node: ast.AST) -> ast.FormattedValue:
    return field_of(value, conversion, placed(ast.JoinedStr([piece(spec, node)]), node) if spec else None, node)


def joined(parts: list[ast.expr], node: ast.AST) -> ast.JoinedStr:
    merged: list[ast.expr] = []
    for part in parts:
        last = merged[-1] if merged else None
        if isinstance(part, ast.Constant) and isinstance(last, ast.Constant):
            merged[-1] = piece(str(last.value) + str(part.value), node)
        elif not (isinstance(part, ast.Constant) and part.value == ""):
            merged.append(part)
    return placed(ast.JoinedStr(merged), node)


def pure(e: ast.expr) -> bool:
    return isinstance(e, ast.Name | ast.Constant)


def field_path(value: ast.expr, path: str, node: ast.AST) -> ast.expr:
    if "".join(m.group(0) for m in FIELD_PATH.finditer(path)) != path:
        raise error_at(node, Code.INVALID_FORMAT, f"`{path}` is not an attribute or an index CPython reads")
    for attr, key in FIELD_PATH.findall(path):
        if attr:
            value = ast.Attribute(value, attr, ast.Load())
        else:
            value = ast.Subscript(value, ast.Constant(int(key) if key.isdigit() else key), ast.Load())
        value = placed(value, node)
    return value


def parsed_fields(node: ast.Call, text: str) -> list[tuple[str, str | None, str | None, str | None]]:
    try:
        return list(string.Formatter().parse(text))
    except ValueError as err:
        raise error_at(node, Code.INVALID_FORMAT, str(err)) from None


def template_parts(node: ast.Call, text: str, field: Field) -> list[ast.expr]:
    parts: list[ast.expr] = []
    for literal, name, spec, conversion in parsed_fields(node, text):
        parts.append(piece(literal, node))
        if name is not None:
            parts.append(field(name, spec or "", conversion))
    return parts


def nested_spec(node: ast.Call, spec: str, field: Field) -> ast.JoinedStr | None:
    if any("{" in (inner or "") for _, _, inner, _ in parsed_fields(node, spec)):
        raise error_at(node, Code.INVALID_FORMAT, "Max string recursion exceeded")
    return joined(template_parts(node, spec, field), node) if spec else None


def conversion_of(node: ast.Call, conversion: str | None) -> int:
    if conversion not in (None, "r", "s"):
        raise error_at(node, Code.INVALID_FORMAT, f"the `!{conversion}` conversion is not supported")
    return ord(conversion) if conversion else -1


def field_head(name: str) -> tuple[str, bool]:
    first = re.split(r"[.\[]", name, maxsplit=1)[0]
    return first, first == "" or first.isdigit()


class FormatCall:
    def __init__(self, node: ast.Call) -> None:
        if starred(node.args) or any(k.arg is None for k in node.keywords):
            raise error_at(node, Code.INVALID_FORMAT, "`format` takes its arguments written out, without `*` or `**`")
        self.node = node
        self.keywords = keyword_values(node)
        self.auto: bool | None = None
        self.next = 0
        self.read: list[ast.expr] = []

    def argument(self, name: str) -> ast.expr:
        first, positional = field_head(name)
        if positional:
            auto = first == ""
            if self.auto is not None and self.auto != auto:
                raise error_at(
                    self.node,
                    Code.INVALID_FORMAT,
                    "cannot switch from automatic field numbering to manual field specification",
                )
            self.auto = auto
            index = self.next if auto else int(first)
            self.next += auto
            if index >= len(self.node.args):
                raise error_at(
                    self.node, Code.INVALID_FORMAT, f"Replacement index {index} out of range for positional args tuple"
                )
            value = self.node.args[index]
        elif first in self.keywords:
            value = self.keywords[first]
        else:
            raise error_at(self.node, Code.INVALID_FORMAT, f"the template reads `{first}`, which `format` is not given")
        self.read.append(value)
        return field_path(value, name[len(first) :], self.node)

    def field(self, name: str, spec: str, conversion: str | None) -> ast.FormattedValue:
        kind, path = conversion_of(self.node, conversion), name[len(field_head(name)[0]) :]
        value = self.argument(name)
        made = field_of(value, kind, nested_spec(self.node, spec, self.field), self.node)
        return given_field(made, len(FIELD_PATH.findall(path)))

    def ordered(self) -> None:
        given = [*self.node.args, *self.keywords.values()]
        if self.read != given and not all(map(pure, given)):
            raise error_at(
                self.node,
                Code.INVALID_FORMAT,
                "the template reads its arguments out of order, twice or not at all, "
                "and CPython evaluates each one once before formatting",
                help_only(ORDER_HELP),
            )


def format_call(node: ast.Call, text: str) -> ast.JoinedStr:
    call = FormatCall(node)
    parts = template_parts(node, text, call.field)
    call.ordered()
    return joined(parts, node)


def format_map_call(node: ast.Call, text: str) -> ast.JoinedStr:
    mapping = sole_argument(node)
    if not isinstance(mapping, ast.Name):
        raise error_at(
            node,
            Code.INVALID_FORMAT,
            "`format_map` takes one dict held in a variable",
            help_only("bind the dict to a name first"),
        )

    def field(name: str, spec: str, conversion: str | None) -> ast.FormattedValue:
        first, positional = field_head(name)
        if positional:
            raise error_at(node, Code.INVALID_FORMAT, "Format string contains positional fields")
        kind, held = conversion_of(node, conversion), placed(ast.Name(mapping.id, ast.Load()), node)
        key = placed(ast.Subscript(held, piece(first, node), ast.Load()), node)
        value = field_path(key, name[len(first) :], node)
        return field_of(value, kind, nested_spec(node, spec, field), node)

    return joined(template_parts(node, text, field), node)


def printf_spec(m: re.Match[str], node: ast.AST) -> tuple[int, str]:
    flags, width, prec, kind = m["flags"], m["width"] or "", m["prec"], m["type"]
    if m["key"] is not None or "*" in (width, prec):
        raise error_at(node, Code.INVALID_FORMAT, "`%` takes neither `%(name)s` nor a `*` width; write an f-string")
    if kind in "ca":
        raise error_at(node, Code.INVALID_FORMAT, f"`%{kind}` is not supported; write an f-string")
    precision = "" if prec is None else f".{prec or 0}"
    if kind in "sr":
        spec = ("<" if "-" in flags else ">") + width + precision if width or precision else ""
        return ord(kind), spec
    if kind in "diuoxX" and precision:
        raise error_at(node, Code.INVALID_FORMAT, f"`%{kind}` takes no precision here; write an f-string")
    align = "<" if "-" in flags else ""
    sign = "+" if "+" in flags else " " if " " in flags else ""
    alt = "#" if "#" in flags and kind not in "diu" else ""
    zero = "0" if "0" in flags and not align else ""
    return -1, f"{align}{sign}{alt}{zero}{width}{precision}{'d' if kind in 'iu' else kind}"


def printf_values(node: ast.BinOp, count: int, lone: set[ast.expr]) -> list[ast.expr]:
    right = node.right
    if isinstance(right, ast.Tuple):
        if starred(right.elts):
            raise error_at(right, Code.INVALID_FORMAT, "`%` takes its values written out, without `*`")
        values = list(right.elts)
    elif count == 1:
        lone.add(right)
        values = [right]
    else:
        raise error_at(
            right, Code.INVALID_FORMAT, f"`%` with {count} fields takes its values written out, as `% (a, b)`"
        )
    if len(values) < count:
        raise error_at(node, Code.INVALID_FORMAT, "not enough arguments for format string")
    if len(values) > count:
        raise error_at(node, Code.INVALID_FORMAT, "not all arguments converted during string formatting")
    return values


def printf(node: ast.BinOp, text: str, lone: set[ast.expr]) -> ast.JoinedStr:
    parts: list[ast.expr] = []
    fields: list[tuple[int, str]] = []
    at = 0
    for m in PRINTF.finditer(text):
        parts.append(piece(text[at : m.start()], node))
        at = m.end()
        if m["type"] == "":
            raise error_at(node, Code.INVALID_FORMAT, "incomplete format")
        if m["type"] not in PRINTF_TYPES:
            code = ord(m["type"])
            message = f"unsupported format character '{m['type']}' (0x{code:x}) at index {m.end() - 1}"
            raise error_at(node, Code.INVALID_FORMAT, message)
        if m["type"] == "%":
            parts.append(piece("%", node))
            continue
        fields.append(printf_spec(m, node))
        parts.append(SLOT)
    parts.append(piece(text[at:], node))
    kinds = {m["type"] for m in PRINTF.finditer(text)}
    built_first = isinstance(node.right, ast.Tuple) and not kinds <= set("sr%")
    values = printf_values(node, len(fields), lone)
    made = [shown(value, *spec, node) for value, spec in zip(values, fields, strict=True)]
    given = iter([given_field(v, 0) for v in made] if built_first else made)
    return joined([next(given) if p is SLOT else p for p in parts], node)


class TemplateRewriter(Transformer):
    def __init__(self, lone: set[ast.expr]) -> None:
        self.lone = lone

    def visit_Call(self, node: ast.Call) -> ast.expr:
        self.generic_visit(node)
        f = node.func
        if isinstance(f, ast.Attribute) and f.attr == "format" and isinstance(f.value, ast.Constant):
            if isinstance(f.value.value, str):
                return format_call(node, f.value.value)
        if isinstance(f, ast.Attribute) and f.attr == "format_map" and isinstance(f.value, ast.Constant):
            if isinstance(f.value.value, str):
                return format_map_call(node, f.value.value)
        return node

    def visit_BinOp(self, node: ast.BinOp) -> ast.expr:
        self.generic_visit(node)
        if isinstance(node.op, ast.Mod) and isinstance(node.left, ast.Constant) and isinstance(node.left.value, str):
            return printf(node, node.left.value, self.lone)
        return node
