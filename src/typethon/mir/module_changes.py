import ast
from collections.abc import Iterator
from dataclasses import replace

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, CompileError, Diagnostics, Fix, Span, error_in, top_of
from typethon.diagnostics.private_names import written_tree
from typethon.middle.contracts import CHANGED, SAID, around, declared_change, without_contract
from typethon.middle.function_names import starts
from typethon.middle.program import Program
from typethon.middle.types import Kind, Mode
from typethon.mir.body import Body, Lookup, Place, Ref, RefKind, Statement, Terminator, borrow_of, span_of_node
from typethon.mir.summaries import Summaries
from typethon.syntax.contracts import OWN
from typethon.syntax.scopes import Scope, global_names, holder, own_parameters, scope_table
from typethon.syntax.walk import walk

Function = ast.FunctionDef | ast.AsyncFunctionDef
Undeclared = tuple[Function, str, int | None, CompileError]
CHANGES_VALUE = "`{function}` changes the module value `{name}`"
LENDS_PART = "this changes a part of `{name}`, which `{function}` only lends"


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


def handed_over(p: ast.arg, file: int | None) -> Fix:
    edits = [] if p.annotation is None else around(p.annotation, OWN)
    placed_edits = tuple(replace(edit, span=replace(edit.span, file=file)) for edit in edits)
    return Fix(SAID[Mode.OWN], Applicability.SAFE, placed_edits, (("typethon", OWN),))


class ModuleChanges:
    def __init__(self, prog: Program, errors: Diagnostics) -> None:
        self.prog, self.errors = prog, errors
        self.trees: dict[int | None, ast.Module] = {}

    def tree(self, file: int | None) -> ast.Module:
        if file not in self.trees:
            self.trees[file] = written_tree(top_of(self.errors.tops, file).text)
        return self.trees[file]

    def aliases(self, at: Span) -> tuple[Function, dict[str, str]] | None:
        function = outer_function(self.tree(at.file), at.line) if self.prog.unfolded else None
        given = None if function is None else self.prog.unfolded.get((at.file, function.lineno))
        return None if function is None or given is None else (function, given)

    def undeclared(self, name: str, span: Span) -> Function | None:
        function = outer_function(self.tree(span.file), span.line)
        if function is None or name in global_names(walk(function)):
            return None
        return function if reads_module(scope_table(function), name) else None

    def lent(self, text: str, at: Span) -> ast.arg | None:
        found = self.aliases(at)
        if found is None:
            return None
        function, given = found
        name = given.get(text, self.prog.renames.get(text, text))
        return next((p for p in without_contract(own_parameters(function.args)) if p.arg == name), None)

    def changes(self, bodies: list[Body], summaries: Summaries) -> Iterator[tuple[str, Span, Span, str]]:
        for body in bodies:
            at_load = starts(body.name)
            if at_load and not self.prog.unfolded:
                continue
            for text, span in module_changes(body):
                if not at_load or self.aliases(span) is not None:
                    yield text, span, span, CHANGES_VALUE
            for change in summaries.lent_changes(body):
                for text, at in change.lent.items():
                    if not at_load or self.aliases(at) is not None:
                        yield text, at, change.span, LENDS_PART

    def found(self, bodies: list[Body], summaries: Summaries) -> Iterator[Undeclared]:
        for text, at, where, message in self.changes(bodies, summaries):
            name = self.prog.renames.get(text, text)
            function = self.undeclared(name, at)
            if function is not None:
                said = message.format(function=function.name, name=name)
                yield function, name, at.file, error_in(where, Code.READONLY_GLOBAL, said)

    def check_lent(self, bodies: list[Body], summaries: Summaries) -> None:
        seen: set[ast.arg] = set()
        for text, at, where, _ in self.changes(bodies, summaries) if self.prog.unfolded else []:
            p = self.lent(text, at)
            if p is not None and p not in seen:
                seen.add(p)
                message = CHANGED.format(name=p.arg)
                self.errors.record(error_in(where, Code.READONLY_PARAMETER, message, fix=handed_over(p, at.file)))

    def check(self, bodies: list[Body], summaries: Summaries) -> None:
        self.check_lent(bodies, summaries)
        first: dict[tuple[Function, str], tuple[int | None, CompileError]] = {}
        missing: dict[Function, list[str]] = {}
        for function, name, file, error in self.found(bodies, summaries):
            if (function, name) not in first:
                first[function, name] = file, error
                missing.setdefault(function, []).append(name)
        for (function, _), (file, error) in first.items():
            fix = declared_change(function, missing[function], file)
            self.errors.record(CompileError(*(replace(d, fix=fix) for d in error.diagnostics)))
