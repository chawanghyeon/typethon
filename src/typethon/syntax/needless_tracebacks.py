import ast

from typethon.diagnostics.errors import (
    Applicability,
    Edit,
    Fix,
    Span,
    deleted_lines,
    replaced,
    source_lines,
    written_after,
)
from typethon.syntax.astutil import tree_text
from typethon.syntax.imports import Imported, imported_by, imports_in
from typethon.syntax.names import identifiers, is_store, untaken
from typethon.syntax.rebinding import FUNCTIONS, blocks, start
from typethon.syntax.scopes import binder_name
from typethon.syntax.walk import parents_in, walk

TRACEBACK = "traceback"
PRINTED, FORMATTED = "print_exc", "format_exc"
MESSAGE = 'write the exception in place of its traceback, as `f"{type(e).__name__}: {e}"`'
APART = (*FUNCTIONS, ast.ClassDef, ast.JoinedStr)


def is_traceback(i: Imported) -> bool:
    return i.absolute and i.module == TRACEBACK


def callees(found: list[Imported]) -> dict[str, str]:
    whole = {f"{i.path}.{name}": name for i in found if i.whole for name in (PRINTED, FORMATTED)}
    return whole | {i.local: i.name for i in found if not i.whole and i.name in (PRINTED, FORMATTED)}


def gives(node: ast.AST, name: str) -> bool:
    return isinstance(node, ast.Name) and node.id == name and is_store(node)


class Traced:
    def __init__(self, source: str) -> None:
        self.source, self.lines = source, source_lines(source)
        self.tree = ast.parse(source)
        self.parents = parents_in(self.tree)
        self.imports = [i for n in walk(self.tree) for i in imported_by(n) if is_traceback(i)]
        self.callees = callees(self.imports)
        self.streams = next((i.local for i in imports_in(self.tree) if i.whole and i.module == "sys"), "sys")

    def call_of(self, node: ast.Name) -> ast.Call | None:
        held = self.parents[node]
        func = held if isinstance(held, ast.Attribute) else node
        call = self.parents[func]
        if not isinstance(call, ast.Call) or call.func is not func or call.args or call.keywords:
            return None
        return call if tree_text(func) in self.callees else None

    def handler_of(self, node: ast.AST) -> ast.ExceptHandler | None:
        while (node := self.parents.get(node, self.tree)) is not self.tree and not isinstance(node, APART):
            if isinstance(node, ast.ExceptHandler):
                return node
        return None

    def function_text(self, node: ast.AST) -> str:
        while (node := self.parents.get(node, self.tree)) is not self.tree:
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                return "\n".join(self.lines[node.lineno - 1 : node.end_lineno])
        return self.source

    def name_for(self, handler: ast.ExceptHandler) -> str | None:
        inside = [n for n in walk(handler) if n is not handler]
        if handler.name is not None:
            held = any(binder_name(n) == handler.name or gives(n, handler.name) for n in inside)
            return None if held else handler.name
        kind, nested = handler.type, self.handler_of(handler) is not None
        if kind is None or nested or any(isinstance(n, ast.ExceptHandler) for n in inside):
            return None
        rest = self.lines[(kind.end_lineno or kind.lineno) - 1].encode()[kind.end_col_offset or 0 :]
        return untaken("e", set(identifiers(self.function_text(handler)))) if rest.lstrip()[:1] == b":" else None

    def shown(self, call: ast.Call, name: str) -> Edit:
        text = f'f"{{type({name}).__name__}}: {{{name}}}"'
        if self.callees[tree_text(call.func)] == PRINTED:
            text = f"print({text}, file={self.streams}.stderr)"
        return replaced(call, text)

    def without_import(self, node: ast.stmt, block: list[ast.stmt]) -> Edit:
        left = [i.alias for i in imported_by(node) if not is_traceback(i)]
        if left:
            return replaced(node, f"import {', '.join(map(tree_text, left))}")
        at, last = block.index(node), node.end_lineno or node.lineno
        if at + 1 < len(block) and block[at + 1].lineno == last:
            return Edit(Span(*start(node), *start(block[at + 1])), "")
        follows = at > 0 and block[at - 1].end_lineno == node.lineno
        return replaced(node, "pass") if len(block) == 1 or follows else deleted_lines(node)

    def import_edits(self) -> list[Edit]:
        gone = dict.fromkeys(i.statement for i in self.imports)
        held = [(s, block) for s in gone for block in blocks(self.parents[s]) if s in block]
        return [self.without_import(s, block) for s, block in held]

    def fix(self) -> Fix | None:
        names = {i.local for i in self.imports}
        found: list[Edit] = []
        named: dict[ast.ExceptHandler, str] = {}
        for call in [self.call_of(n) for n in walk(self.tree) if isinstance(n, ast.Name) and n.id in names]:
            handler = None if call is None else self.handler_of(call)
            name = None if handler is None else self.name_for(handler)
            if call is None or handler is None or name is None:
                return None
            named[handler] = name
            found.append(self.shown(call, name))
        given = [written_after(h.type, f" as {name}") for h, name in named.items() if h.type and h.name is None]
        needs = (("sys", ""),) if any("print(" in e.content for e in found) else ()
        return Fix(MESSAGE, Applicability.UNSAFE, (*found, *given, *self.import_edits()), needs)


def without_tracebacks(source: str) -> Fix | None:
    return Traced(source).fix()
