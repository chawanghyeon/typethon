import ast
from collections import Counter
from dataclasses import dataclass, field
from typing import TypeAlias

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, Diagnostics, error_at
from typethon.libraries.re.groups import Groups, certain_groups, shared_groups
from typethon.libraries.re.regex_compile import (
    ASCII,
    DOTALL,
    IGNORECASE,
    MULTILINE,
    UNICODE,
    VERBOSE,
    Regex,
    compile_regex,
    parse_pattern,
)
from typethon.syntax.annotation_parts import union_parts
from typethon.syntax.arguments import given_arguments
from typethon.syntax.expressions import int_literal, named
from typethon.syntax.names import rebound_name
from typethon.syntax.scopes import binder_name, global_names, names_module
from typethon.syntax.walk import walk
from typethon.validate.class_shape import constant

FLAGS = {
    "NOFLAG": 0,
    "I": IGNORECASE,
    "IGNORECASE": IGNORECASE,
    "M": MULTILINE,
    "MULTILINE": MULTILINE,
    "S": DOTALL,
    "DOTALL": DOTALL,
    "X": VERBOSE,
    "VERBOSE": VERBOSE,
    "A": ASCII,
    "ASCII": ASCII,
    "U": UNICODE,
    "UNICODE": UNICODE,
}
Text: TypeAlias = str | bytes
UNSUPPORTED_FLAGS = ("L", "LOCALE", "T", "TEMPLATE", "DEBUG")
NO_MATCHING = ("compile", "escape")


@dataclass(frozen=True)
class Signature:
    params: tuple[str, ...]
    required: int


SEARCHING = Signature(("pattern", "string", "flags"), 2)
SUBSTITUTING = Signature(("pattern", "repl", "string", "count", "flags"), 3)
POSITIONED = Signature(("string", "pos", "endpos"), 1)
SUBSTITUTED = Signature(("repl", "string", "count"), 2)
MODULE = {
    "compile": Signature(("pattern", "flags"), 1),
    "match": SEARCHING,
    "search": SEARCHING,
    "fullmatch": SEARCHING,
    "finditer": SEARCHING,
    "findall": SEARCHING,
    "split": Signature(("pattern", "string", "maxsplit", "flags"), 2),
    "sub": SUBSTITUTING,
    "subn": SUBSTITUTING,
    "escape": Signature(("pattern",), 1),
}
METHODS = {
    "match": POSITIONED,
    "search": POSITIONED,
    "fullmatch": POSITIONED,
    "finditer": POSITIONED,
    "findall": POSITIONED,
    "split": Signature(("string", "maxsplit"), 1),
    "sub": SUBSTITUTED,
    "subn": SUBSTITUTED,
}


@dataclass
class Known:
    text: Text | None = None
    flags: int | None = None
    pid: int | None = None


@dataclass
class Frame:
    names: set[str]
    single: set[str]
    known: dict[str, Known] = field(default_factory=dict)


@dataclass(frozen=True)
class Operation:
    name: str
    pid: int
    args: dict[str, ast.expr]


@dataclass(frozen=True)
class Compiled:
    regexes: tuple[Regex, ...]


class Registry:
    def __init__(self) -> None:
        self.keys: dict[tuple[Text, int], int] = {}
        self.found: list[Regex] = []
        self.certain: list[frozenset[int]] = []

    def pid(self, text: Text, flags: int, node: ast.AST) -> int:
        key = (text, flags)
        if key not in self.keys:
            self.found.append(compile_regex(text, node, flags, rust=False))
            self.certain.append(certain_groups(parse_pattern(text, node, flags)))
            self.keys[key] = len(self.found) - 1
        return self.keys[key]

    def of_bytes(self, pid: int) -> bool:
        return isinstance(self.found[pid].pattern, bytes)

    def groups(self, pids: frozenset[int]) -> Groups:
        return shared_groups([self.found[p] for p in pids], [self.certain[p] for p in pids])


def fail(code: Code, node: ast.AST, message: str) -> CompileError:
    return error_at(node, code, message)


def written_text(e: ast.expr) -> Text | None:
    return e.value if isinstance(e, ast.Constant) and isinstance(e.value, str | bytes) else None


def added(left: Text | None, right: Text | None) -> Text | None:
    if isinstance(left, str) and isinstance(right, str):
        return left + right
    return left + right if isinstance(left, bytes) and isinstance(right, bytes) else None


def binds(n: ast.AST) -> list[str]:
    if rebound_name(n):
        return [n.id]
    name = binder_name(n)
    if name is not None:
        return [name]
    if isinstance(n, ast.alias):
        return [(n.asname or n.name).partition(".")[0]]
    return []


def changed_inside(nodes: list[ast.AST]) -> set[str]:
    inner = [n for n in nodes if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)]
    return global_names([*nodes, *(part for n in inner for part in walk(n))], ast.Nonlocal)


class Patterns:
    def __init__(self, tree: ast.Module, errors: Diagnostics, registry: Registry) -> None:
        self.errors = errors
        self.registry = registry
        self.frames: list[Frame] = []
        self.declared = global_names(walk(tree))

    def enter(self, nodes: list[ast.AST], params: list[str]) -> Frame:
        stores: Counter[str] = Counter(params)
        simple: dict[str, ast.expr] = {}
        for n in nodes:
            stores.update(binds(n))
            found = constant(n)
            if found is not None:
                simple[found[0]] = found[1].value
        changed = self.declared | (changed_inside(nodes) if self.frames else set())
        local = global_names(nodes)
        names = {n for n in stores if n not in local or not self.frames}
        frame = Frame(names, {n for n in names if stores[n] == 1})
        self.frames.append(frame)
        for name, value in sorted(simple.items(), key=lambda item: item[1].lineno):
            if stores[name] == 1 and name not in changed:
                with self.errors.within(value):
                    self.learn(frame, name, value)
        return frame

    def learn(self, frame: Frame, name: str, value: ast.expr) -> None:
        pid = self.pattern_of(value)
        text = None if pid is not None else self.text_of(value)
        flags = None if pid is not None or text is not None else self.flags_of(value)
        if pid is not None or text is not None or flags is not None:
            frame.known[name] = Known(text, flags, pid)

    def binding(self, name: str) -> tuple[Frame, Known | None] | None:
        for frame in reversed(self.frames):
            if name in frame.names:
                return frame, frame.known.get(name)
        return None

    def known(self, name: str) -> Known | None:
        found = self.binding(name)
        return None if found is None else found[1]

    def is_re(self, e: ast.expr) -> bool:
        return named(e, ("re",)) and (names_module(e) or self.binding("re") is None)

    def text_of(self, e: ast.expr) -> Text | None:
        text = written_text(e)
        if text is not None:
            return text
        if isinstance(e, ast.Name):
            known = self.known(e.id)
            return None if known is None else known.text
        if isinstance(e, ast.BinOp) and isinstance(e.op, ast.Add):
            return added(self.text_of(e.left), self.text_of(e.right))
        return None

    def flag_named(self, e: ast.Attribute) -> int | None:
        if e.attr in UNSUPPORTED_FLAGS:
            raise fail(Code.UNSUPPORTED_SYNTAX, e, f"`re.{e.attr}` is not supported; the flags are I, M, S, X, A and U")
        return FLAGS.get(e.attr)

    def flags_of(self, e: ast.expr) -> int | None:
        if (number := int_literal(e)) is not None:
            return number
        if isinstance(e, ast.Attribute) and self.is_re(e.value):
            return self.flag_named(e)
        if isinstance(e, ast.Name):
            known = self.known(e.id)
            return None if known is None else known.flags
        parts = [self.flags_of(part) for part in union_parts(e) or ()]
        known_parts = [part for part in parts if part is not None]
        return known_parts[0] | known_parts[1] if len(known_parts) == 2 else None

    def pattern_of(self, e: ast.expr) -> int | None:
        if isinstance(e, ast.Name):
            known = self.known(e.id)
            return None if known is None else known.pid
        if not (isinstance(e, ast.Call) and isinstance(e.func, ast.Attribute) and self.is_re(e.func.value)):
            return None
        if e.func.attr != "compile":
            return None
        return self.pattern_id(self.module_args(e, "compile"))

    def pattern_id(self, args: dict[str, ast.expr]) -> int | None:
        given, flags = args["pattern"], args.get("flags")
        inner = self.pattern_of(given)
        if inner is not None:
            if flags is not None and self.flags_of(flags) != 0:
                raise fail(Code.INVALID_ARGUMENTS, flags, "flags cannot be given with a compiled pattern")
            return inner
        text = self.text_of(given)
        value = 0 if flags is None else self.flags_of(flags)
        return None if text is None or value is None else self.registry.pid(text, value, given)

    def bound_args(self, node: ast.Call, signature: Signature, label: str) -> dict[str, ast.expr]:
        found = given_arguments(node, signature.params, label)
        missing = [p for p in signature.params[: signature.required] if p not in found]
        if missing:
            raise fail(Code.INVALID_ARGUMENTS, node, f"`{label}` is missing `{missing[0]}`")
        return found

    def module_args(self, node: ast.Call, name: str) -> dict[str, ast.expr]:
        return self.bound_args(node, MODULE[name], f"re.{name}")

    def operation_of(self, node: ast.Call) -> Operation | None:
        func = node.func
        if not isinstance(func, ast.Attribute):
            return None
        name = func.attr
        if self.is_re(func.value):
            if name not in MODULE or name in NO_MATCHING:
                return None
            args = self.module_args(node, name)
            known = self.pattern_id(args)
            return None if known is None else Operation(name, known, args)
        pid = self.pattern_of(func.value) if name in METHODS else None
        if pid is None:
            return None
        return Operation(name, pid, self.bound_args(node, METHODS[name], f"Pattern.{name}"))
