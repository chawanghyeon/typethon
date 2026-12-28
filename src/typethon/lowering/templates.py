import ast
import re
import string
from collections.abc import Callable, Iterator
from dataclasses import dataclass

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.middle.format_spec import given_after_sizes, given_field
from typethon.syntax.astutil import placed
from typethon.syntax.calls import keyword_values, sole_argument, starred
from typethon.syntax.expressions import int_literal, string_literal
from typethon.syntax.new_nodes import called, loaded
from typethon.syntax.walk import Transformer, copied

FIELD_PATH = re.compile(r"\.([^.\[]+)|\[([^\]]+)\]")
PRINTF = re.compile(r"(?P<flags>[-+ #0]*)(?P<width>\*|[0-9]+)?(?:\.(?P<prec>\*|[0-9]*))?[hlL]?(?P<type>.?)", re.DOTALL)
PRINTF_TYPES = "diouxXeEfFgGcrsa%"
BY_VALUE = {"a", "c"}
UNREAD_VALUES = "not all arguments converted during string formatting"
ORDER_HELP = "store each argument in a variable first, or write an f-string"
Field = Callable[[str, str, str | None], ast.FormattedValue]


@dataclass(frozen=True)
class Printed:
    flags: str
    width: ast.expr | str
    prec: ast.expr | str | None
    kind: str
    value: ast.expr


@dataclass(frozen=True)
class Percent:
    start: int
    end: int
    key: str | None
    flags: str
    width: str
    prec: str | None
    kind: str

    def stars(self) -> int:
        return [self.width, self.prec].count("*")


def piece(text: str, node: ast.AST) -> ast.Constant:
    return placed(ast.Constant(text), node)


def field_of(value: ast.expr, conversion: int, spec: ast.expr | None, node: ast.AST) -> ast.FormattedValue:
    return placed(ast.FormattedValue(value, conversion, spec), node)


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
            value = ast.Subscript(value, ast.Constant(int(key) if key.isdecimal() else key), ast.Load())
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
    return first, first == "" or first.isdecimal()


def read_in_order(node: ast.expr, read: list[ast.expr], given: list[ast.expr]) -> None:
    if read != given and not all(map(pure, given)):
        raise error_at(
            node,
            Code.INVALID_FORMAT,
            "the template reads its arguments out of order, twice or not at all, "
            "and CPython evaluates each one once before formatting",
            help_only(ORDER_HELP),
        )


class FormatCall:
    def __init__(self, node: ast.Call) -> None:
        if starred(node.args) or any(k.arg is None for k in node.keywords):
            raise error_at(node, Code.INVALID_FORMAT, "`format` takes its arguments written out, or one `**name` alone")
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


def unpacked_mapping(node: ast.Call) -> ast.Name | None:
    if node.args or len(node.keywords) != 1 or node.keywords[0].arg is not None:
        return None
    value = node.keywords[0].value
    return value if isinstance(value, ast.Name) else None


def format_call(node: ast.Call, text: str) -> ast.JoinedStr:
    mapping = unpacked_mapping(node)
    if mapping is not None:
        return format_map_call(placed(ast.Call(node.func, [mapping], []), node), text)
    call = FormatCall(node)
    parts = template_parts(node, text, call.field)
    read_in_order(node, call.read, [*node.args, *call.keywords.values()])
    return joined(parts, node)


def entry(mapping: ast.Name, key: str, node: ast.AST) -> ast.expr:
    return placed(ast.Subscript(loaded(mapping.id, node), piece(key, node), ast.Load()), node)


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
        kind = conversion_of(node, conversion)
        value = field_path(entry(mapping, first, node), name[len(first) :], node)
        return field_of(value, kind, nested_spec(node, spec, field), node)

    return joined(template_parts(node, text, field), node)


def below_zero(size: ast.expr, then: str, other: str, node: ast.AST) -> ast.expr:
    if then == other:
        return piece(then, node)
    test = placed(ast.Compare(copied(size), [ast.Lt()], [placed(ast.Constant(0), node)]), node)
    return field_of(placed(ast.IfExp(test, piece(then, node), piece(other, node)), node), -1, None, node)


def precision_parts(field: Printed, node: ast.AST) -> list[ast.expr]:
    if field.prec is None:
        return []
    if isinstance(field.prec, str):
        return [piece(f".{field.prec or 0}", node)]
    kept = called("max", [field.prec, placed(ast.Constant(0), node)], node)
    return [piece(".", node), field_of(kept, -1, None, node)]


def width_parts(field: Printed, middle: str, node: ast.AST) -> list[ast.expr]:
    flags, width, text = field.flags, field.width, field.kind in "sr"
    left, zero = "-" in flags, "0" in flags and "-" not in flags and not text
    if isinstance(width, str):
        sized = not text or width != "" or field.prec is not None
        align = "<" if left and sized else ">" if text and sized else ""
        return [piece(f"{align}{middle}{'0' if zero else ''}{width}", node)]
    side = below_zero(width, "<", "<" if left else "" if zero else ">", node)
    size = field_of(called("abs", [width], node), -1, None, node)
    return [side, piece(middle, node), below_zero(width, "", "0" if zero else "", node), size]


def printed(field: Printed, node: ast.AST) -> ast.FormattedValue:
    flags, kind = field.flags, field.kind
    if kind in BY_VALUE:
        raise error_at(node, Code.INVALID_FORMAT, f"`%{kind}` is not supported; write an f-string")
    if kind in "diuoxX" and field.prec is not None:
        raise error_at(node, Code.INVALID_FORMAT, f"`%{kind}` takes no precision here; write an f-string")
    text = kind in "sr"
    sign = "+" if "+" in flags else " " if " " in flags else ""
    alt = "#" if "#" in flags and kind not in "diu" else ""
    parts = [*width_parts(field, "" if text else sign + alt, node), *precision_parts(field, node)]
    spec = joined([*parts, piece("" if text else "d" if kind in "iu" else kind, node)], node)
    return field_of(field.value, ord(kind) if text else -1, spec if spec.values else None, node)


def star_size(node: ast.AST, size: ast.expr) -> tuple[ast.expr | str, bool]:
    below = isinstance(size, ast.UnaryOp) and isinstance(size.op, ast.USub)
    count = int_literal(size.operand if isinstance(size, ast.UnaryOp) and below else size)
    if count is not None:
        return str(abs(count)), below or count < 0
    if not isinstance(size, ast.Name):
        message = "a `*` width or precision takes an int or a variable, as the template reads it more than once"
        raise error_at(size, Code.INVALID_FORMAT, message, help_only(ORDER_HELP))
    return size, False


def written_field(m: Percent, node: ast.AST, values: Iterator[ast.expr]) -> Printed:
    flags = m.flags
    width: ast.expr | str = m.width
    prec: ast.expr | str | None = m.prec
    if width == "*":
        width, negative = star_size(node, next(values))
        flags += "-" if negative else ""
    if prec == "*":
        prec, negative = star_size(node, next(values))
        prec = "0" if negative else prec
    return Printed(flags, width, prec, m.kind, next(values))


def keyed_values(node: ast.BinOp, keys: list[str | None]) -> list[ast.expr]:
    right, named = node.right, [key for key in keys if key is not None]
    if len(named) != len(keys):
        raise error_at(node, Code.INVALID_FORMAT, "a template has `%(name)s` fields or plain ones, not both")
    if isinstance(right, ast.Name):
        return [entry(right, key, node) for key in named]
    if not isinstance(right, ast.Dict) or None in map(literal_key, right.keys):
        message = "`%(name)s` reads a dict held in a variable, or one written out with text keys"
        raise error_at(right, Code.INVALID_FORMAT, message, help_only("bind the dict to a name first"))
    given = dict(zip(map(literal_key, right.keys), right.values, strict=True))
    missing = next((key for key in named if key not in given), None)
    if missing is not None:
        raise error_at(right, Code.INVALID_FORMAT, f"the template reads `{missing}`, which the dict does not hold")
    read = [given[key] for key in named]
    read_in_order(node, read, right.values)
    return read


def literal_key(key: ast.expr | None) -> str | None:
    return None if key is None else string_literal(key)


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
        raise error_at(node, Code.INVALID_FORMAT, UNREAD_VALUES)
    return values


def key_end(text: str, at: int, node: ast.AST) -> int:
    depth = 1
    for i in range(at, len(text)):
        depth += {"(": 1, ")": -1}.get(text[i], 0)
        if depth == 0:
            return i
    raise error_at(node, Code.INVALID_FORMAT, "incomplete format key")


def percent_at(text: str, start: int, node: ast.AST) -> Percent:
    keyed = text.startswith("(", start + 1)
    closed = key_end(text, start + 2, node) if keyed else start
    m = PRINTF.match(text, closed + 1)
    assert m is not None
    key = text[start + 2 : closed] if keyed else None
    return Percent(start, m.end(), key, m["flags"], m["width"] or "", m["prec"], m["type"])


def percent_fields(text: str, node: ast.AST) -> Iterator[Percent]:
    start = text.find("%")
    while start >= 0:
        field = percent_at(text, start, node)
        yield known_percent(field, node)
        start = text.find("%", field.end)


def known_percent(m: Percent, node: ast.AST) -> Percent:
    if m.kind == "":
        raise error_at(node, Code.INVALID_FORMAT, "incomplete format")
    if m.kind not in PRINTF_TYPES or (m.kind == "%" and m.end - m.start != 2):
        seen = m.kind if m.kind.isascii() and m.kind.isprintable() else "?"
        message = f"unsupported format character '{seen}' (0x{ord(m.kind):x}) at index {m.end - 1}"
        raise error_at(node, Code.INVALID_FORMAT, message)
    if m.key is not None and m.stars():
        raise error_at(node, Code.INVALID_FORMAT, "a `%(name)s` field takes no `*`; write an f-string")
    return m


def built_first(right: ast.expr, fields: list[Percent]) -> bool:
    plain = all(m.kind in "sr" and not m.stars() for m in fields)
    return isinstance(right, ast.Dict) or (isinstance(right, ast.Tuple) and not plain)


def reads_values(text: str) -> bool:
    return "%" in text.replace("%%", "")


def printf(node: ast.BinOp, text: str, lone: set[ast.expr], numbers: set[ast.FormattedValue]) -> ast.JoinedStr:
    found = list(percent_fields(text, node))
    fields = [m for m in found if m.kind != "%"]
    if any(m.key is not None for m in fields):
        values = keyed_values(node, [m.key for m in fields])
    else:
        values = printf_values(node, sum(1 + m.stars() for m in fields), lone)
    source = iter(values)
    made = [printed(written_field(m, node, source), node) for m in fields]
    numbers.update(v for v, m in zip(made, fields, strict=True) if m.kind in "diu")
    first = built_first(node.right, fields)
    given = iter([given_after_sizes(v) for v in made] if first else made)
    parts: list[ast.expr] = []
    at = 0
    for m in found:
        parts += [piece(text[at : m.start], node), piece("%", node) if m.kind == "%" else next(given)]
        at = m.end
    return joined([*parts, piece(text[at:], node)], node)


class TemplateRewriter(Transformer):
    def __init__(self, lone: set[ast.expr], truncated: set[ast.FormattedValue]) -> None:
        self.lone, self.truncated = lone, truncated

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
        text = string_literal(node.left) if isinstance(node.op, ast.Mod) else None
        if text is None or not (reads_values(text) or isinstance(node.right, ast.Tuple)):
            return node
        by_value = any(m.kind in BY_VALUE for m in percent_fields(text, node))
        return node if by_value else printf(node, text, self.lone, self.truncated)
