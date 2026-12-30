import ast
import operator
from collections.abc import Callable
from dataclasses import dataclass

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.middle.library import Expansion, Libraries, Library
from typethon.middle.special import CLASS_CONSTANT
from typethon.middle.types import ClassRules
from typethon.syntax.astutil import anchor_of, placed, shared_at, source_at
from typethon.syntax.calls import called_name
from typethon.syntax.declarations import decorated_by
from typethon.syntax.expressions import int_literal, is_literal, named, string_literal
from typethon.syntax.import_forms import imports_name
from typethon.syntax.new_nodes import called, loaded, name_import, written_call
from typethon.syntax.scopes import NameMap, Shadowing
from typethon.syntax.statements import after_imports, only_name
from typethon.validate.class_shape import class_parts

CLASHES = (
    "__init__",
    "__str__",
    "__repr__",
    "__eq__",
    "__bool__",
    "__or__",
    "__and__",
    "__xor__",
    "__invert__",
    "__contains__",
    "__iter__",
    "name",
    "value",
)
OPERATORS: dict[type[ast.operator], Callable[[int, int], int]] = {
    ast.BitOr: operator.or_,
    ast.BitAnd: operator.and_,
    ast.BitXor: operator.xor,
}
LIMIT = 2**62
SHARED = ClassRules(handle=True, key="$hash_value")
HELPERS = """
def Flag__length(n: int) -> int:
    if n < 0:
        n = -n
    size = 0
    while n > 0:
        size += 1
        n //= 2
    return size


def Flag__bits(n: int) -> str:
    text = ""
    while n > 0:
        text = str(n % 2) + text
        n //= 2
    return text


def Flag__bin(num: int, max_bits: int) -> str:
    size = Flag__length(num)
    sign = "0"
    digits = Flag__bits(num)
    if num < 0:
        sign = "1"
        digits = Flag__bits(2**size + num)
        digits = "0" * (size - len(digits)) + digits
    if len(digits) < max_bits:
        digits = sign * (max_bits - len(digits)) + digits
    return f"0b{sign} {digits}"
"""


@dataclass
class Flags:
    name: str
    values: dict[str, int]
    singles: list[tuple[str, int]]
    mask: int


def is_flag(node: ast.stmt) -> bool:
    return isinstance(node, ast.ClassDef) and len(node.bases) == 1 and named(node.bases[0], ("Flag",))


def evaluate(e: ast.expr, known: dict[str, int], last: list[int]) -> int:
    written = int_literal(e)
    if written is not None:
        found = written
    elif isinstance(e, ast.Call) and called_name(e) == "auto" and not e.args and not e.keywords:
        found = 2 ** max(last).bit_length() if last else 1
    elif named(e, known):
        found = known[e.id]
    elif isinstance(e, ast.BinOp) and type(e.op) in OPERATORS:
        found = OPERATORS[type(e.op)](evaluate(e.left, known, last), evaluate(e.right, known, last))
    else:
        raise error_at(
            e,
            Code.INVALID_CLASS_DEFINITION,
            "the value of a flag is an int, `auto()`, an earlier member, or `|`, `&` and `^` of them",
        )
    if not 0 <= found < LIMIT:
        raise error_at(e, Code.INVALID_CLASS_DEFINITION, "the value of a flag is an int from 0 below 2**62")
    return found


def single_bit(v: int) -> bool:
    return v > 0 and (v & (v - 1)) == 0


def member_values(node: ast.ClassDef, members: list[ast.Assign]) -> Flags:
    flags = Flags(node.name, {}, [], 0)
    last: list[int] = []
    singles_mask = 0
    for m in members:
        target = only_name(m)
        if target.id.startswith("_") or target.id in CLASHES:
            raise error_at(m, Code.INVALID_CLASS_DEFINITION, f"`{target.id}` is not a member name a flag can use")
        value = evaluate(m.value, flags.values, last)
        last.append(value)
        flags.values[target.id] = value
        flags.mask |= value
        if single_bit(value) and value not in (v for _, v in flags.singles):
            flags.singles.append((target.id, value))
            singles_mask |= value
    if not flags.singles or singles_mask != flags.mask:
        raise error_at(
            node,
            Code.INVALID_CLASS_DEFINITION,
            "every bit of a flag value is the value of a member with that one bit",
            help_only("add a member for each single bit that a combined member uses"),
        )
    return flags


def exact_names(flags: Flags) -> list[tuple[str, int]]:
    seen: set[int] = set()
    first: list[tuple[str, int]] = []
    for name, value in flags.values.items():
        if value not in seen:
            seen.add(value)
            first.append((name, value))
    return first


def name_lines(flags: Flags) -> list[str]:
    lines = ["    @property", "    def name(self) -> str | None:", "        v = self.value"]
    for name, value in exact_names(flags):
        lines += [f"        if v == {value}:", f"            return {name!r}"]
    lines += ["        if v == 0:", "            return None", "        parts: list[str] = []"]
    for name, value in flags.singles:
        lines += [f"        if (v & {value}) != 0:", f"            parts.append({name!r})"]
    return [*lines, '        return "|".join(parts)']


def invalid_message(flags: Flags) -> str:
    lines = "\\n    given {Flag__bin(value, width)}\\n  allowed {Flag__bin(" + str(flags.mask) + ", width)}"
    return f"<flag '{flags.name}'> invalid value {{value}}{lines}"


def init_lines(flags: Flags) -> list[str]:
    everything = 2 ** flags.mask.bit_length() - 1
    width = flags.mask.bit_length()
    return [
        "    def __init__(self, value: int) -> None:",
        f"        if value < {~everything} or value > {everything} or (value & {everything ^ flags.mask}) != 0:",
        "            width = Flag__length(value)",
        f"            if width < {width}:",
        f"                width = {width}",
        f'            raise ValueError(f"{invalid_message(flags)}")',
        "        if value < 0:",
        f"            value = {everything + 1} + value",
        "        self.$bits: int = value",
        "    @property",
        "    def value(self) -> int:",
        "        return self.$bits",
    ]


def operator_lines(flags: Flags) -> list[str]:
    name = flags.name
    singles = sum(v for _, v in flags.singles)
    lines: list[str] = []
    for method, symbol in (("__or__", "|"), ("__and__", "&"), ("__xor__", "^")):
        lines += [
            f'    def {method}(self, other: "{name}") -> "{name}":',
            f"        return {name}(self.value {symbol} other.value)",
        ]
    return [
        *lines,
        f'    def __invert__(self) -> "{name}":',
        f"        return {name}({singles} & ~self.value)",
        f'    def __contains__(self, other: "{name}") -> bool:',
        "        return (other.value & self.value) == other.value",
        f'    def __eq__(self, other: "{name}") -> bool:',
        "        return self.value == other.value",
        "    def $hash_value(self) -> int:",
        "        return self.value",
        "    def __bool__(self) -> bool:",
        "        return self.value != 0",
    ]


def shown_lines(name: str) -> list[str]:
    return [
        "    def __str__(self) -> str:",
        "        n = self.name",
        "        if n is None:",
        f'            return f"{name}({{self.value}})"',
        f'        return f"{name}.{{n}}"',
        "    def __repr__(self) -> str:",
        "        n = self.name",
        "        if n is None:",
        f'            return f"<{name}: {{self.value}}>"',
        f'        return f"<{name}.{{n}}: {{self.value}}>"',
        "    def __format__(self, spec: str) -> str:",
        "        return format(str(self), spec)",
    ]


def iter_lines(flags: Flags) -> list[str]:
    lines = [f'    def __iter__(self) -> "Iterator[{flags.name}]":']
    for _, value in flags.singles:
        lines += [f"        if (self.value & {value}) != 0:", f"            yield {flags.name}({value})"]
    return lines


def class_source(flags: Flags) -> str:
    members = ", ".join(f"{flags.name}({value})" for _, value in flags.singles)
    body = [
        *init_lines(flags),
        *name_lines(flags),
        *shown_lines(flags.name),
        *operator_lines(flags),
        *iter_lines(flags),
    ]
    tail = [f"def ${flags.name}__members() -> list[{flags.name}]:", f"    return [{members}]"]
    named = [f"def ${flags.name}__named(key: str) -> {flags.name}:"]
    for name, value in flags.values.items():
        named += [f"    if key == {name!r}:", f"        return {flags.name}({value})"]
    named += ["    raise KeyError(key)"]
    return "\n".join([f"class {flags.name}:", *body, "", "", *tail, "", "", *named])


def kept_members(node: ast.ClassDef) -> tuple[list[ast.Assign], list[ast.FunctionDef]]:
    members, methods, others = class_parts(node)
    for item in others:
        if not isinstance(item, ast.Pass) and not (isinstance(item, ast.Expr) and is_literal(item.value)):
            raise error_at(item, Code.INVALID_CLASS_DEFINITION, "a flag body holds members and methods")
    return members, methods


def member_getters(flags: Flags, node: ast.ClassDef) -> list[ast.stmt]:
    made: list[ast.stmt] = []
    for name, value in flags.values.items():
        given = called(flags.name, [placed(ast.Constant(value), node)], node)
        read = source_at(f'@property\ndef {name}(self) -> "{flags.name}":\n    return {flags.name}({value})', node)
        vars(read[0])[CLASS_CONSTANT] = given, None
        made += read
    return made


def lower_flag(node: ast.ClassDef, executable: bool) -> tuple[Flags, list[ast.stmt]]:
    if node.keywords or node.decorator_list:
        raise error_at(
            node,
            Code.INVALID_CLASS_DEFINITION,
            "a flag has the one base `Flag` and no keyword or decorator; its boundary is `STRICT`",
        )
    members, methods = kept_members(node)
    flags = member_values(node, members)
    for item in methods:
        if item.name in CLASHES or item.name in flags.values:
            raise error_at(item, Code.NAME_CONFLICT, f"`{node.name}` already has `{item.name}`")
        if decorated_by(item, "classmethod") and item.args.args:
            NameMap({item.args.args[0].arg: node.name}).visit(item)
    made = source_at(class_source(flags), node)
    cls = made[0]
    assert isinstance(cls, ast.ClassDef)
    written = {item.name for item in methods}
    cls.body = [s for s in cls.body if not (isinstance(s, ast.FunctionDef) and s.name in written)] + methods
    cls.body += [] if executable else member_getters(flags, node)
    return flags, made


class FlagUses(Shadowing):
    def __init__(self, flags: dict[str, Flags]) -> None:
        super().__init__()
        self.flags = flags

    def members(self, e: ast.expr) -> ast.expr:
        name = self.visible(e, self.flags)
        if name is None:
            return e
        return written_call(f"${name}__members", [], e)

    def member(self, e: ast.expr) -> tuple[str, int] | None:
        name = self.visible(e.value, self.flags) if isinstance(e, ast.Attribute) else None
        found = self.flags[name].values.get(e.attr) if name is not None and isinstance(e, ast.Attribute) else None
        return None if name is None or found is None else (name, found)

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        self.generic_visit(node)
        found = self.member(node) if isinstance(node.ctx, ast.Load) else None
        return node if found is None else written_call(found[0], [placed(ast.Constant(found[1]), node)], node)

    def visit_Subscript(self, node: ast.Subscript) -> ast.expr:
        self.generic_visit(node)
        name = self.visible(node.value, self.flags) if isinstance(node.ctx, ast.Load) else None
        if name is None:
            return node
        found = self.flags[name].values.get(string_literal(node.slice) or "")
        if found is None:
            return written_call(f"${name}__named", [node.slice], node)
        return written_call(name, [placed(ast.Constant(found), node)], node)

    def visit_MatchValue(self, node: ast.MatchValue) -> ast.pattern:
        found = self.member(node.value)
        if found is None:
            self.generic_visit(node)
            return node
        bits = placed(ast.MatchValue(placed(ast.Constant(found[1]), node)), node)
        return placed(ast.MatchClass(loaded(found[0], node), [], ["$bits"], [bits]), node)

    def visit_For(self, node: ast.For | ast.comprehension) -> ast.AST:
        self.generic_visit(node)
        node.iter = self.members(node.iter)
        return node

    visit_comprehension = visit_For

    def visit_Call(self, node: ast.Call) -> ast.expr:
        self.generic_visit(node)
        what = called_name(node)
        single = len(node.args) == 1 and not node.keywords and what in ("list", "len")
        name = self.visible(node.args[0], self.flags) if single else None
        if name is None:
            return node
        if what == "len":
            return placed(ast.Constant(len(self.flags[name].singles)), node)
        return self.members(node.args[0])


def lower_flags(tree: ast.Module, given: Expansion) -> None:
    if not imports_name(tree, "enum", "Flag"):
        return
    errors, found = given.errors, dict[str, Flags]()
    known = len(errors.found)
    lowered: dict[ast.stmt, list[ast.stmt]] = {}
    for node in tree.body:
        with errors.within():
            if is_flag(node):
                assert isinstance(node, ast.ClassDef)
                found[node.name], lowered[node] = lower_flag(node, given.executable)
    errors.settle_after(known, tree)
    first = next((node for node in tree.body if node in lowered), None)
    if first is None:
        return
    anchor = anchor_of(tree.body)
    body: list[ast.stmt] = []
    for node in tree.body:
        body += source_at(HELPERS, shared_at(node)) if node is first else []
        body += lowered.get(node, [node])
    tree.body = body
    if not imports_name(tree, "collections.abc", "Iterator"):
        at = after_imports(tree.body)
        tree.body.insert(at, name_import("collections.abc", "Iterator", anchor))
    ruled = Library("$program", class_rules=dict.fromkeys(found, SHARED))
    given.libraries = Libraries((*given.libraries.known, ruled))
    FlagUses(found).visit(tree)
