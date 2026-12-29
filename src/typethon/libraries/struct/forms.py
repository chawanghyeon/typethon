import ast
import re
import struct
import sys
from collections import Counter
from dataclasses import dataclass
from typing import TypeGuard

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Diagnostics, error_at, help_only
from typethon.middle.natives import built
from typethon.resolve.constant_arguments import assigned_once
from typethon.syntax.arguments import given_arguments
from typethon.syntax.astutil import anchor_of, placed
from typethon.syntax.calls import sole_argument, starred
from typethon.syntax.expressions import string_literal
from typethon.syntax.import_forms import (
    imports_module,
    imports_name,
    module_reads,
    plain_import,
    reads_member,
    reads_module,
    unfold_imports,
)
from typethon.syntax.made_names import made_name
from typethon.syntax.new_nodes import called, loaded, name_import
from typethon.syntax.scopes import global_names, scope_table
from typethon.syntax.statements import after_imports, assigned_name, assigned_value, replaced_in
from typethon.syntax.substitution import Replaced
from typethon.syntax.walk import Transformer, check_items, own_nodes, visit_items, walk

MODULE = "struct"
SELVES = ("self", "cls")
BUFFER = "bytearray"
NAMES = ("pack", "pack_into", "unpack", "unpack_from", "iter_unpack", "calcsize", "Struct", "error")
ERROR = "_struct_error"
MODES = "@=<>!"
INT_CODES = "bBhHiIlLqQnNP"
SIGNED_CODES = "bhilqn"
FLOAT_CODES = "fd"
UNSUPPORTED_CODES = {"e": "half-precision floats", "p": "Pascal strings"}
KINDS = {"int": "int", "float": "float", "bool": "bool", "char": "bytes", "bytes": "bytes"}
PARAMETERS = {
    "pack": ("format",),
    "pack_into": ("format",),
    "unpack": ("format", "buffer"),
    "unpack_from": ("format", "buffer", "offset"),
    "iter_unpack": ("format", "buffer"),
    "calcsize": ("format",),
}
OBJECT_PARAMETERS = {
    "pack": (),
    "pack_into": (),
    "unpack": ("buffer",),
    "unpack_from": ("buffer", "offset"),
    "iter_unpack": ("buffer",),
}
KEPT = "a `struct.Struct` is kept in a variable of the module or of a function, and used where it stands"
KEPT_ADVICE = 'write `head = struct.Struct("<I")`, and read it by `head.pack(...)`, `head.unpack(...)` or `head.size`'
PLACES = {"pack": 0, "pack_into": 2}
DEPENDS = {"int": ("bytes",), "float": ("bytes",), "real": ("read",)}
ACTUAL = "at offset {start} (actual buffer size is {len(data)})"
STARTED = (
    "    start = offset + len(data) if offset < 0 else offset",
    "    if start < 0:",
    '        raise _struct_error(f"offset {offset} out of range for {len(data)}-byte buffer")',
)
ITEM = re.compile(r"(\d*)(.)", re.DOTALL)

HELPERS = {
    "bytes": """
def ttw__struct_bytes(value: int, size: int, little: bool) -> bytes:
    out: list[int] = []
    for i in range(size):
        out.append((value >> (8 * i)) & 255)
    if not little:
        out.reverse()
    return bytes(out)
""",
    "int": """
def ttw__struct_int(value: int, size: int, little: bool, signed: bool, under: str, over: str) -> bytes:
    if value < 0 and not signed:
        raise _struct_error(under)
    if size < 8:
        high = (1 << (8 * size - 1)) - 1 if signed else (1 << (8 * size)) - 1
        if value < -high - 1:
            raise _struct_error(under)
        if value > high:
            raise _struct_error(over)
    return ttw__struct_bytes(value, size, little)
""",
    "float": """
def ttw__struct_float(value: float, size: int, little: bool, checked: bool) -> bytes:
    return ttw__struct_bytes(ttw__native_fs_float_bits(value, size, checked), size, little)
""",
    "char": """
def ttw__struct_char(value: bytes) -> bytes:
    if len(value) != 1:
        raise _struct_error("char format requires a bytes object of length 1")
    return value
""",
    "text": """
def ttw__struct_text(value: bytes, count: int) -> bytes:
    if len(value) >= count:
        return value[:count]
    return value + bytes(count - len(value))
""",
    "read": """
def ttw__struct_read(data: bytes, start: int, size: int, little: bool, signed: bool) -> int:
    value = 0
    for i in range(size - 1):
        value = value | (data[start + (i if little else size - 1 - i)] << (8 * i))
    top = data[start + (size - 1 if little else 0)]
    if size == 8:
        value = value | ((top - 256 if top >= 128 else top) << 56)
        if value < 0 and not signed:
            raise OverflowError("an unsigned 64-bit value does not fit in a typethon int")
        return value
    value = value | (top << (8 * (size - 1)))
    if signed and top >= 128:
        value -= 1 << (8 * size)
    return value
""",
    "real": """
def ttw__struct_real(data: bytes, start: int, size: int, little: bool) -> float:
    return ttw__native_fs_bits_float(ttw__struct_read(data, start, size, little, True), size)
""",
}


@dataclass(frozen=True)
class Field:
    code: str
    kind: str
    offset: int
    width: int
    count: int


@dataclass(frozen=True)
class Layout:
    mode: str
    little: bool
    size: int
    fields: tuple[Field, ...]


def kind_of(code: str) -> str:
    if code in INT_CODES:
        return "int"
    if code in FLOAT_CODES:
        return "float"
    return {"?": "bool", "c": "char", "s": "bytes"}[code]


def mode_of(text: str) -> tuple[str, str]:
    if text[:1] != "" and text[0] in MODES:
        return text[0], text[1:]
    return "@", text


def layout_of(text: str, node: ast.AST) -> Layout:
    try:
        size = struct.calcsize(text)
    except struct.error as e:
        raise error_at(node, Code.INVALID_ARGUMENTS, f"`struct` format {text!r}: {e}") from None
    mode, body = mode_of(text)
    for code, what in UNSUPPORTED_CODES.items():
        if code in body:
            message = f"a `struct` format with '{code}' needs {what}, which is not supported"
            raise error_at(node, Code.UNSUPPORTED_SYNTAX, message)
    fields: list[Field] = []
    before = ""
    for count_text, code in ITEM.findall("".join(body.split())):
        count = int(count_text) if count_text else 1
        unit = struct.calcsize(mode + code)
        start = struct.calcsize(f"{mode}{before}{count}{code}") - count * unit
        fields += item_fields(code, count, start, unit)
        before += f"{count}{code}"
    little = mode == "<" or (mode in "@=" and sys.byteorder == "little")
    return Layout(mode, little, size, tuple(fields))


def item_fields(code: str, count: int, start: int, unit: int) -> list[Field]:
    if code == "s":
        return [Field(code, "bytes", start, count, count)]
    if code == "x":
        return []
    return [Field(code, kind_of(code), start + k * unit, unit, 1) for k in range(count)]


def refusal(layout: Layout, f: Field, value: float) -> str:
    try:
        struct.pack(layout.mode + f.code, value)
    except (struct.error, OverflowError) as e:
        return str(e)
    return ""


def piece(f: Field, k: int, layout: Layout) -> str:
    little = layout.little
    if f.kind == "int":
        signed = f.code in SIGNED_CODES
        bits = 8 * f.width - signed
        under, over = refusal(layout, f, -(1 << bits) - 1 if signed else -1), refusal(layout, f, 1 << bits)
        if under == "":
            return f"ttw__struct_bytes(a{k}, {f.width}, {little})"
        return f"ttw__struct_int(a{k}, {f.width}, {little}, {signed}, {under!r}, {over!r})"
    if f.kind == "float":
        checked = refusal(layout, f, sys.float_info.max) != ""
        return f"ttw__struct_float(a{k}, {f.width}, {little}, {checked})"
    if f.kind == "bool":
        return f'(b"\\x01" if a{k} else b"\\x00")'
    if f.kind == "char":
        return f"ttw__struct_char(a{k})"
    return f"ttw__struct_text(a{k}, {f.count})"


def value_params(layout: Layout) -> str:
    return ", ".join(f"a{k}: {KINDS[f.kind]}" for k, f in enumerate(layout.fields))


def started(size: int, short: str) -> list[str]:
    return [
        f"    if offset < 0 and offset + {size} > 0:",
        f'        raise _struct_error(f"{short} {size} bytes at offset {{offset}}")',
        *STARTED,
    ]


def into_source(name: str, layout: Layout) -> str:
    size = layout.size
    needed = f"pack_into requires a buffer of at least {{start + {size}}} bytes for packing {size} bytes"
    lines = [
        f"def {name}(data: inout[bytearray], offset: int, {value_params(layout)}) -> None:",
        *started(size, "no space to pack"),
        f"    if len(data) - start < {size}:",
        f'        raise _struct_error(f"{needed} {ACTUAL}")',
        f"    data[start : start + {size}] = bytes({size})",
    ]
    for k, f in enumerate(layout.fields):
        lines.append(f"    data[start + {f.offset} : start + {f.offset + f.width}] = {piece(f, k, layout)}")
    return "\n".join(lines) + "\n"


def pack_source(name: str, layout: Layout) -> str:
    params = value_params(layout)
    parts: list[str] = []
    cursor = 0
    for k, f in enumerate(layout.fields):
        parts += [f"bytes({f.offset - cursor})"] if f.offset > cursor else []
        parts.append(piece(f, k, layout))
        cursor = f.offset + f.width
    parts += [f"bytes({layout.size - cursor})"] if layout.size > cursor else []
    joined = f'b"".join([{", ".join(parts)}])' if parts else 'b""'
    return f"def {name}({params}) -> bytes:\n    return {joined}\n"


def reader(f: Field, base: str, little: bool) -> str:
    at = f"{base} + {f.offset}"
    if f.kind == "int":
        return f"ttw__struct_read(data, {at}, {f.width}, {little}, {f.code in SIGNED_CODES})"
    if f.kind == "float":
        return f"ttw__struct_real(data, {at}, {f.width}, {little})"
    if f.kind == "bool":
        return f"(data[{at}] != 0)"
    return f"data[{at} : {at} + {f.width}]"


def tuple_type(layout: Layout) -> str:
    return f"tuple[{', '.join(KINDS[f.kind] for f in layout.fields)}]"


def values(layout: Layout, base: str) -> str:
    return "(" + "".join(f"{reader(f, base, layout.little)}, " for f in layout.fields) + ")"


def unpack_source(name: str, layout: Layout) -> str:
    size = layout.size
    lines = [
        f"def {name}(data: bytes) -> {tuple_type(layout)}:",
        f"    if len(data) != {size}:",
        f'        raise _struct_error("unpack requires a buffer of {size} bytes")',
        f"    return {values(layout, '0')}",
    ]
    return "\n".join(lines) + "\n"


def from_source(name: str, layout: Layout) -> str:
    size = layout.size
    head = f"unpack_from requires a buffer of at least {{start + {size}}} bytes for unpacking {size} bytes"
    lines = [
        f"def {name}(data: bytes, offset: int) -> {tuple_type(layout)}:",
        *started(size, "not enough data to unpack"),
        f"    if len(data) - start < {size}:",
        f'        raise _struct_error(f"{head} {ACTUAL}")',
        f"    return {values(layout, 'start')}",
    ]
    return "\n".join(lines) + "\n"


def iter_source(name: str, layout: Layout) -> str:
    size = layout.size
    lines = [
        f"def {name}(data: bytes) -> list[{tuple_type(layout)}]:",
        f"    if len(data) % {size} != 0:",
        f'        raise _struct_error("iterative unpacking requires a buffer of a multiple of {size} bytes")',
        f"    out: list[{tuple_type(layout)}] = []",
        f"    for base in range(0, len(data), {size}):",
        f"        out.append({values(layout, 'base')})",
        "    return out",
    ]
    return "\n".join(lines) + "\n"


SOURCES = {
    "pack": pack_source,
    "pack_into": into_source,
    "unpack": unpack_source,
    "unpack_from": from_source,
    "iter_unpack": iter_source,
}


def values_of(node: ast.Call, method: str, params: tuple[str, ...]) -> list[ast.expr]:
    given = given_arguments(node, params, f"struct.{method}")
    return [given[k] for k in params if k in given]


def packed(node: ast.Call, method: str, layout: Layout, args: list[ast.expr]) -> list[ast.expr]:
    if node.keywords or starred(args):
        raise error_at(node, Code.INVALID_ARGUMENTS, f"`struct.{method}` takes its values written out, one by one")
    given = len(args) - PLACES[method]
    if given < 0:
        raise error_at(node, Code.INVALID_ARGUMENTS, f"`{method}` takes a `bytearray`, an offset and the values")
    if given != len(layout.fields):
        message = f"struct.error: {method} expected {len(layout.fields)} items for packing (got {given})"
        raise error_at(node, Code.INVALID_ARGUMENTS, message)
    return args


def counted(node: ast.Call, method: str, layout: Layout, args: list[ast.expr]) -> list[ast.expr]:
    if method in PLACES:
        return packed(node, method, layout, args)
    if not args:
        raise error_at(node, Code.INVALID_ARGUMENTS, f"`{method}` takes the bytes to read")
    if not layout.fields:
        raise error_at(node, Code.UNSUPPORTED_SYNTAX, f"`{method}` of a format that holds no values is not supported")
    if method == "iter_unpack" and layout.size == 0:
        raise error_at(node, Code.INVALID_ARGUMENTS, "cannot iteratively unpack with a struct of length 0")
    return [*args, placed(ast.Constant(0), node)] if method == "unpack_from" and len(args) == 1 else args


def makes_object(e: ast.AST | None) -> TypeGuard[ast.Call]:
    return isinstance(e, ast.Call) and reads_member(e.func, MODULE, "Struct")


def object_format(e: ast.expr) -> str | None:
    given = sole_argument(e) if makes_object(e) else None
    return None if given is None else string_literal(given)


class Formats(Replaced):
    def __init__(self, values: dict[str, ast.expr], members: dict[tuple[str, str], ast.expr]) -> None:
        super().__init__(values)
        self.members = members
        self.owner = ""

    def visit_ClassDef(self, node: ast.ClassDef) -> ast.ClassDef:
        outer, self.owner = self.owner, node.name
        self.generic_visit(node)
        self.owner = outer
        return node

    def member(self, e: ast.Attribute) -> ast.expr:
        if not isinstance(e.value, ast.Name) or (self.hides(e.value.id) and e.value.id not in SELVES):
            return e
        value = self.members.get((self.owner if e.value.id in SELVES else e.value.id, e.attr))
        return e if value is None else placed(ast.Constant(string_literal(value)), e)

    def visit_Name(self, node: ast.Name) -> ast.expr:
        return node

    def written(self, e: ast.expr) -> ast.expr:
        if isinstance(e, ast.Attribute):
            return self.member(e)
        return super().visit_Name(e) if isinstance(e, ast.Name) else e

    def visit_Call(self, node: ast.Call) -> ast.Call:
        self.generic_visit(node)
        if isinstance(node.func, ast.Attribute) and reads_module(node.func.value, MODULE):
            node.args[:1] = [self.written(e) for e in node.args[:1]]
            for kw in node.keywords:
                kw.value = self.written(kw.value) if kw.arg == "format" else kw.value
        return node


class Structs(Transformer):
    def __init__(self, kept: set[ast.AST]) -> None:
        self.kept = kept
        self.made: dict[tuple[str, str], str] = {}
        self.sources: list[str] = []

    def function(self, method: str, text: str, node: ast.AST) -> ast.Name:
        key = (method, text)
        if key not in self.made:
            name = f"ttw__struct_{method}_{len(self.made)}"
            self.sources.append(SOURCES[method](name, layout_of(text, node)))
            self.made[key] = name
        return loaded(made_name(self.made[key]), node)

    def module_call(self, node: ast.Call, method: str) -> tuple[str, str, list[ast.expr]]:
        text = string_literal(node.args[0]) if node.args else None
        if text is None:
            message = f"`struct.{method}` takes a format written out as a text"
            raise error_at(node, Code.INVALID_ARGUMENTS, message, help_only("write the format as a string literal"))
        if method in PLACES:
            return method, text, node.args[1:]
        return method, text, values_of(node, method, PARAMETERS[method])[1:]

    def swept(self, node: ast.Call) -> tuple[str, str, list[ast.expr]] | None:
        f = node.func
        if not isinstance(f, ast.Attribute):
            return None
        if reads_module(f.value, MODULE) and f.attr in PARAMETERS:
            return self.module_call(node, f.attr)
        text = object_format(f.value)
        if text is None or f.attr not in OBJECT_PARAMETERS:
            return None
        args = node.args if f.attr in PLACES else values_of(node, f.attr, OBJECT_PARAMETERS[f.attr])
        return f.attr, text, args

    def visit_Call(self, node: ast.Call) -> ast.expr:
        self.generic_visit(node)
        found = self.swept(node)
        if found is None:
            return node
        method, text, args = found
        layout = layout_of(text, node)
        if method == "calcsize":
            return placed(ast.Constant(layout.size), node)
        return called(self.function(method, text, node).id, counted(node, method, layout, args), node)

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        self.generic_visit(node)
        if reads_member(node, MODULE, "error"):
            return loaded(ERROR, node)
        text = object_format(node.value)
        if text is not None and node.attr in ("size", "format"):
            return placed(ast.Constant(layout_of(text, node).size if node.attr == "size" else text), node)
        return node

    def visit_Assign(self, node: ast.Assign | ast.AnnAssign) -> ast.stmt | None:
        if node in self.kept:
            return None
        self.generic_visit(node)
        return node

    visit_AnnAssign = visit_Assign


def module_constants(tree: ast.Module) -> dict[str, ast.expr]:
    once, given = assigned_once(tree), [(assigned_name(s) or "", assigned_value(s)) for s in tree.body]
    return {name: e for name, e in given if name in once and e is not None and string_literal(e) is not None}


def class_constants(tree: ast.Module) -> dict[tuple[str, str], ast.expr]:
    classes = [n for n in walk(tree) if isinstance(n, ast.ClassDef)]
    bodies = [(c.name, name, assigned_value(s)) for c in classes for s in c.body if (name := assigned_name(s))]
    given = Counter(name for _, name, _ in bodies)
    given.update(n.attr for n in walk(tree) if isinstance(n, ast.Attribute) and not isinstance(n.ctx, ast.Load))
    return {
        (owner, name): value
        for owner, name, value in bodies
        if given[name] == 1 and value is not None and string_literal(value) is not None
    }


def struct_object(node: ast.stmt, made: ast.Call, name: str, fixed: bool) -> ast.expr:
    if object_format(made) is None:
        raise error_at(node, Code.INVALID_ARGUMENTS, "`struct.Struct` takes a format written out as a text")
    if not fixed:
        message = f"`{name}` is a `struct.Struct`, and another statement gives it a value too"
        raise error_at(node, Code.INVALID_ARGUMENTS, message, help_only("give each value a name of its own"))
    return made


def inline_objects(tree: ast.Module, errors: Diagnostics) -> set[ast.AST]:
    nodes, kept = list(walk(tree)), set[ast.AST]()
    outer = global_names(nodes) | global_names(nodes, ast.Nonlocal)
    for block in [n for n in nodes if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef | ast.Module)]:
        sites, objects = scope_table(block).sites, dict[str, ast.expr]()
        for node in own_nodes(block):
            name, made = assigned_name(node), assigned_value(node)
            if name is None or not isinstance(node, ast.stmt) or not makes_object(made):
                continue
            with errors.within():
                objects[name] = struct_object(node, made, name, name not in outer and len(sites[name]) == 1)
                kept.add(node)
        block.body = replaced_in(block.body, Replaced(objects)) if objects else block.body
    return kept


def prelude(sources: list[str]) -> str:
    text = "\n".join(sources)
    wanted: set[str] = set()
    work = [name for name in HELPERS if f"ttw__struct_{name}(" in text]
    while work:
        name = work.pop()
        if name not in wanted:
            wanted.add(name)
            work += DEPENDS.get(name, ())
    head = "from typethon import inout\n" if "inout[" in text else ""
    return head + "\n".join(HELPERS[name] for name in HELPERS if name in wanted) + "\n" + text


def leftovers(stmt: ast.stmt) -> None:
    for node in walk(stmt):
        if makes_object(node):
            raise error_at(node, Code.UNSUPPORTED_SYNTAX, KEPT, help_only(KEPT_ADVICE))
    for node in module_reads(stmt, MODULE):
        message = f"`struct.{node.attr}` is not supported"
        raise error_at(node, Code.UNSUPPORTED_SYNTAX, message, help_only(f"typethon has {', '.join(NAMES)}"))


def needed_imports(tree: ast.Module, structs: Structs, at: ast.stmt) -> list[ast.stmt]:
    fills = any(method == "pack_into" for method, _ in structs.made)
    buffer = [name_import(BUFFER, BUFFER, at)] if fills and not imports_name(tree, BUFFER, BUFFER) else []
    return [name_import(MODULE, "error", at, ERROR), *buffer]


def lower_struct(tree: ast.Module, errors: Diagnostics) -> None:
    if not imports_module(tree, MODULE):
        return
    unfold_imports(tree, MODULE, NAMES, errors)
    tree.body = replaced_in(tree.body, Formats(module_constants(tree), class_constants(tree)))
    known = len(errors.found)
    structs = Structs(inline_objects(tree, errors))
    errors.settle_after(known, tree)
    anchor = next((s for s in tree.body if plain_import(s, MODULE)), None)
    if anchor is None:
        return
    tree.body = [stmt for stmt in tree.body if not plain_import(stmt, MODULE)]
    visit_items(tree, structs, errors)
    check_items(tree, leftovers, errors)
    start = after_imports(tree.body)
    made = built(prelude(structs.sources), anchor_of([anchor]))
    tree.body[start:start] = [*needed_imports(tree, structs, anchor), *made]
