import ast
from collections.abc import Iterator

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Diagnostics, Span, error_in, top_of
from typethon.middle.contracts import declared_change
from typethon.middle.program import INIT, Program
from typethon.middle.types import Kind
from typethon.mir.body import Body, Lookup, Place, Ref, RefKind, Statement, Terminator, borrow_of, span_of_node, written
from typethon.syntax.scopes import Scope, global_names, holder, scope_table
from typethon.syntax.walk import walk

Function = ast.FunctionDef | ast.AsyncFunctionDef


def outer_function(tree: ast.AST, line: int) -> Function | None:
    for node in getattr(tree, "body", []):
        if isinstance(node, ast.ClassDef | Function) and node.lineno <= line <= (node.end_lineno or line):
            return node if isinstance(node, Function) else outer_function(node, line)
    return None


def reads_module(scope: Scope, name: str) -> bool:
    here = any(n.id == name for n in scope.reads) and holder(scope, name) is None
    return here or any(reads_module(inner, name) for inner in scope.children)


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
                yield body.locals[place.local].text, span_of_node(node)


class ModuleChanges:
    def __init__(self, prog: Program, errors: Diagnostics) -> None:
        self.prog, self.errors = prog, errors
        self.trees: dict[int | None, ast.Module] = {}

    def tree(self, file: int | None) -> ast.Module:
        if file not in self.trees:
            self.trees[file] = ast.parse(top_of(self.errors.tops, file).text)
        return self.trees[file]

    def undeclared(self, name: str, span: Span) -> Function | None:
        function = outer_function(self.tree(span.file), span.line)
        if function is None or name in global_names(walk(function)):
            return None
        return function if reads_module(scope_table(function), name) else None

    def found(self, bodies: list[Body]) -> dict[tuple[Function, str], Span]:
        found: dict[tuple[Function, str], Span] = {}
        for body in bodies:
            for text, span in () if body.name == INIT else module_changes(body):
                name = self.prog.renames.get(text, text)
                function = self.undeclared(name, span)
                if function is not None:
                    found.setdefault((function, name), span)
        return found

    def check(self, bodies: list[Body]) -> None:
        found = self.found(bodies)
        missing: dict[Function, list[str]] = {}
        for function, name in found:
            missing.setdefault(function, []).append(name)
        for (function, name), span in found.items():
            message = f"`{function.name}` changes the module value `{name}`"
            fix = declared_change(function, missing[function], span.file)
            self.errors.record(error_in(span, Code.READONLY_GLOBAL, message, fix=fix))
