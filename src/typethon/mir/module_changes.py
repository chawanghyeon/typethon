import ast
from collections.abc import Iterator

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, Diagnostics, Span, error_in, top_of
from typethon.middle.contracts import declared_change
from typethon.middle.program import INIT, Program
from typethon.middle.types import Kind
from typethon.mir.body import Body, Lookup, Place, Ref, RefKind, Statement, Terminator, borrow_of, written
from typethon.syntax.walk import walk

Function = ast.FunctionDef | ast.AsyncFunctionDef


def outer_function(tree: ast.AST, line: int) -> Function | None:
    for node in getattr(tree, "body", []):
        if isinstance(node, ast.ClassDef | Function) and node.lineno <= line <= (node.end_lineno or line):
            return node if isinstance(node, Function) else outer_function(node, line)
    return None


def changed_place(node: Statement | Terminator) -> Place | None:
    borrowed = borrow_of(node)
    if isinstance(borrowed, Ref | Lookup) and borrowed.kind is RefKind.MUT:
        return borrowed.place
    return written(node)


def module_changes(body: Body) -> Iterator[tuple[str, Span]]:
    for block in body.blocks:
        for node in [*block.statements, block.terminator]:
            place = changed_place(node)
            if place is not None and body.locals[place.local].kind is Kind.GLOBAL:
                yield body.locals[place.local].text, vars(node)["span"]


class ModuleChanges:
    def __init__(self, prog: Program, errors: Diagnostics) -> None:
        self.prog, self.errors = prog, errors
        self.trees: dict[int | None, ast.Module] = {}
        self.reported: set[tuple[int | None, int, str]] = set()

    def tree(self, file: int | None) -> ast.Module:
        if file not in self.trees:
            self.trees[file] = ast.parse(top_of(self.errors.tops, file).text)
        return self.trees[file]

    def undeclared(self, name: str, span: Span) -> Function | None:
        function = outer_function(self.tree(span.file), span.line)
        nodes = [] if function is None else list(walk(function))
        declared = any(isinstance(n, ast.Global) and name in n.names for n in nodes)
        named = any(isinstance(n, ast.Name) and n.id == name for n in nodes)
        return function if named and not declared else None

    def error(self, name: str, span: Span) -> CompileError | None:
        name = self.prog.renames.get(name, name)
        function = self.undeclared(name, span)
        if function is None or (span.file, function.lineno, name) in self.reported:
            return None
        self.reported.add((span.file, function.lineno, name))
        message = f"`{function.name}` changes the module value `{name}`"
        return error_in(span, Code.READONLY_GLOBAL, message, fix=declared_change(function, name, span.file))

    def check(self, body: Body) -> None:
        made = body.name == INIT or not self.prog.executable
        for name, span in () if made else module_changes(body):
            error = self.error(name, span)
            if error is not None:
                self.errors.record(error)
