import ast
from collections.abc import Iterator
from dataclasses import replace

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, Diagnostics, Span, error_in, top_of
from typethon.middle.contracts import declared_change
from typethon.middle.function_names import starts
from typethon.middle.program import Program
from typethon.middle.types import Kind
from typethon.mir.body import Body, Lookup, Place, Ref, RefKind, Statement, Terminator, borrow_of, span_of_node
from typethon.mir.summaries import Summaries
from typethon.syntax.scopes import Scope, global_names, holder, scope_table
from typethon.syntax.walk import walk

Function = ast.FunctionDef | ast.AsyncFunctionDef
Undeclared = tuple[Function, str, int | None, CompileError]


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
    return node.written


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

    def found(self, bodies: list[Body], summaries: Summaries) -> Iterator[Undeclared]:
        for body in [body for body in bodies if not starts(body.name)]:
            for text, span in module_changes(body):
                name = self.prog.renames.get(text, text)
                function = self.undeclared(name, span)
                if function is not None:
                    message = f"`{function.name}` changes the module value `{name}`"
                    yield function, name, span.file, error_in(span, Code.READONLY_GLOBAL, message)
            for change in summaries.lent_changes(body):
                for text, at in change.lent.items():
                    name = self.prog.renames.get(text, text)
                    function = self.undeclared(name, at)
                    if function is not None:
                        message = f"this changes a part of `{name}`, which `{function.name}` only lends"
                        yield function, name, at.file, error_in(change.span, Code.READONLY_GLOBAL, message)

    def check(self, bodies: list[Body], summaries: Summaries) -> None:
        first: dict[tuple[Function, str], tuple[int | None, CompileError]] = {}
        missing: dict[Function, list[str]] = {}
        for function, name, file, error in self.found(bodies, summaries):
            if (function, name) not in first:
                first[function, name] = file, error
                missing.setdefault(function, []).append(name)
        for (function, _), (file, error) in first.items():
            fix = declared_change(function, missing[function], file)
            self.errors.record(CompileError(*(replace(d, fix=fix) for d in error.diagnostics)))
