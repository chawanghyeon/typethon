import ast
from collections.abc import Iterable

from typethon.diagnostics.errors import Diagnostics
from typethon.lowering.file_lowering import STREAMS, opens_file
from typethon.syntax.astutil import placed
from typethon.syntax.calls import STREAM_CALL, called_name, is_method, keyword_values
from typethon.syntax.expressions import leaves, string_literal
from typethon.syntax.import_forms import (
    imports_module,
    module_named,
    put_module_before,
    reads_member,
    reads_module,
    unfold_imports,
)
from typethon.syntax.imports import Imported, taken_imports
from typethon.syntax.new_nodes import called, called_method, constants_at, module_import, part_of
from typethon.syntax.statements import after_imports
from typethon.syntax.walk import Transformer, parents_in

MODULE, SYS, PIPED = "io", "sys", "connect_read_pipe"
TEXT, BYTES = "TextIO", "BinaryIO"
UNSUPPORTED = "UnsupportedOperation"
OPENED = "$opened"
TYPING = (TEXT, BYTES, "IO")
STANDS_FOR = {
    "TextIOBase": TEXT,
    "BufferedIOBase": BYTES,
    "RawIOBase": BYTES,
    "TextIOWrapper": TEXT,
    "BufferedReader": BYTES,
    "BufferedWriter": BYTES,
}
KNOWN = ("StringIO", "BytesIO", UNSUPPORTED, *STANDS_FOR)
MOVED = ("close", "flush", "seek", "tell", "truncate", "reconfigure")
PLAIN = {"write", "writelines", "read", "readline", "readlines", *MOVED}
READERS = {("json", "load"): 0, ("json", "dump"): 1, ("tomllib", "load"): 0}
KEPT = 9
Parents = dict[ast.AST, ast.AST]


class FileNames(Transformer):
    def __init__(self, taken: list[Imported], errors: Diagnostics) -> None:
        self.typed = {i.path for i in taken}
        self.errors = errors

    def visit_Subscript(self, node: ast.Subscript) -> ast.expr:
        if isinstance(node.value, ast.Name) and node.value.id == "IO" and "IO" in self.typed:
            held = node.slice.id if isinstance(node.slice, ast.Name) else ""
            return part_of(module_named(MODULE, node), BYTES if held == "bytes" else TEXT, node)
        self.generic_visit(node)
        return node

    def visit_Name(self, node: ast.Name) -> ast.expr:
        if node.id in self.typed and node.id in (TEXT, BYTES) and isinstance(node.ctx, ast.Load):
            return part_of(module_named(MODULE, node), node.id, node)
        return node

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        self.generic_visit(node)
        if not reads_module(node.value, MODULE):
            return node
        if node.attr == UNSUPPORTED:
            return placed(ast.Name(node.attr, node.ctx), node)
        if node.attr in (TEXT, BYTES):
            advice = f"write `from typing import {node.attr}` and `{node.attr}`"
            self.errors.unsupported(node, f"`io` has no `{node.attr}`; it is a name of `typing`", advice)
        node.attr = STANDS_FOR.get(node.attr, node.attr)
        return node


def is_typing_file(i: Imported) -> bool:
    return i.absolute and i.module == "typing" and i.name in TYPING


def name_files(tree: ast.Module, errors: Diagnostics) -> None:
    unfold_imports(tree, MODULE, KNOWN, errors)
    taken = taken_imports(tree, is_typing_file)
    put_module_before(tree, taken, MODULE)
    if taken or imports_module(tree, MODULE):
        FileNames(taken, errors).visit(tree)


def stream_number(e: ast.AST) -> int | None:
    if not isinstance(e, ast.Attribute):
        return None
    if reads_module(e.value, SYS):
        return STREAMS.get(e.attr)
    inner = e.value
    whole = e.attr == "buffer" and isinstance(inner, ast.Attribute) and reads_module(inner.value, SYS)
    return STREAMS.get(f"{inner.attr}.buffer") if whole and isinstance(inner, ast.Attribute) else None


def is_binary(call: ast.Call) -> bool:
    mode = call.args[1] if len(call.args) > 1 else keyword_values(call).get("mode")
    return mode is not None and "b" in (string_literal(leaves(mode)[0]) or "")


def bound_name(e: ast.AST, parents: Parents) -> str | None:
    parent = parents.get(e)
    target = None
    if isinstance(parent, ast.withitem):
        target = parent.optional_vars
    elif isinstance(parent, ast.Assign) and len(parent.targets) == 1:
        target = parent.targets[0]
    return target.id if isinstance(target, ast.Name) else None


def stays(use: ast.AST, parents: Parents) -> bool:
    parent = parents.get(use)
    if isinstance(parent, ast.Attribute):
        call = parents.get(parent)
        return parent.attr in PLAIN and isinstance(call, ast.Call) and call.func is parent
    if isinstance(parent, ast.withitem):
        return parent.context_expr is use and isinstance(use, ast.Name) and parent.optional_vars is None
    if isinstance(parent, ast.keyword):
        return given_to_library(parent, parents[parent])
    if isinstance(parent, ast.For):
        return parent.iter is use and isinstance(parent.target, ast.Name) and not parent.orelse
    return isinstance(parent, ast.Call) and (read_whole(parent, use) or is_method(parent, PIPED))


def given_to_library(keyword: ast.keyword, call: ast.AST) -> bool:
    return keyword.arg == "file" and called_name(call) == "print"


def read_whole(call: ast.Call, use: ast.AST) -> bool:
    return any(
        reads_member(call.func, *key) and len(call.args) > at and call.args[at] is use for key, at in READERS.items()
    )


class Scope:
    def __init__(self, trees: Iterable[ast.AST]) -> None:
        self.parents: Parents = {}
        for tree in trees:
            self.parents |= parents_in(tree)
        self.nodes = [n for n in self.parents if isinstance(n, ast.expr)]
        self.opened = [n for n in self.nodes if isinstance(n, ast.Call) and opens_file(n)]

    def held(self) -> set[str]:
        bound = {name: n for n in self.opened if (name := bound_name(n, self.parents)) is not None}
        stored = [n for n in self.nodes if isinstance(n, ast.Name) and n.id in bound]
        return {n.id for n in stored if not self.fits(n)}

    def fits(self, name: ast.Name) -> bool:
        if isinstance(name.ctx, ast.Load):
            return stays(name, self.parents)
        parent = self.parents[name]
        value = parent.context_expr if isinstance(parent, ast.withitem) else getattr(parent, "value", None)
        return isinstance(parent, ast.withitem | ast.Assign) and value in self.opened

    def escaping(self) -> dict[ast.AST, tuple[str, ast.expr | None]]:
        held = self.held()
        found: dict[ast.AST, tuple[str, ast.expr | None]] = {}
        for call in self.opened:
            name = bound_name(call, self.parents)
            if name in held or (name is None and not stays(call, self.parents)):
                found[call] = (BYTES if is_binary(call) else TEXT, call)
        for node in self.nodes:
            number = stream_number(node)
            inner = number is not None and stream_number(self.parents[node]) is not None
            if number is not None and not inner and not stays(node, self.parents):
                stream = called(STREAM_CALL, list(constants_at([number + KEPT], node)), node)
                found[node] = (BYTES if number > 2 else TEXT, stream)
        return found


class Owned(Transformer):
    def __init__(self, found: dict[ast.AST, tuple[str, ast.expr | None]]) -> None:
        self.found = found

    def visit(self, node: ast.AST) -> ast.AST:
        kind, made = self.found.pop(node, ("", None))
        self.generic_visit(node)
        if made is None:
            return node
        return called_method(part_of(module_named(MODULE, node), kind, node), OPENED, [made], node)


def functions_apart(tree: ast.Module) -> list[list[ast.AST]]:
    functions = [s for s in tree.body if isinstance(s, ast.FunctionDef | ast.AsyncFunctionDef)]
    methods = [m for c in tree.body if isinstance(c, ast.ClassDef) for m in c.body]
    rest: list[ast.AST] = [s for s in tree.body if s not in functions and not isinstance(s, ast.ClassDef)]
    apart: list[list[ast.AST]] = [[s] for s in (*functions, *methods)]
    return [*apart, rest]


def own_files(tree: ast.Module) -> None:
    found: dict[ast.AST, tuple[str, ast.expr | None]] = {}
    for scope in functions_apart(tree):
        found |= Scope(scope).escaping()
    if not found:
        return
    Owned(found).visit(tree)
    if not imports_module(tree, MODULE):
        at = after_imports(tree.body)
        tree.body.insert(at, module_import(MODULE, tree.body[at]))
