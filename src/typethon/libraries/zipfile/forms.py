import ast
from collections.abc import Iterable

from typethon.diagnostics.errors import Diagnostics
from typethon.syntax.astutil import placed, write_as
from typethon.syntax.calls import called_name, keyword_values
from typethon.syntax.contracts import written_contract
from typethon.syntax.expressions import dotted_name, named, string_literal
from typethon.syntax.import_forms import reads_member, rewrites_module
from typethon.syntax.names import names_of
from typethon.syntax.new_nodes import loaded, part_of
from typethon.syntax.statements import assigned_name
from typethon.syntax.walk import Transformer, copied, walk

MODULE = "zipfile"
ARCHIVE = "ZipFile"
TESTER = "is_zipfile"
READS, WRITES = "r", ("w", "x", "a")
BUFFERS = ("BytesIO", "BinaryIO", "BufferedIOBase", "BufferedReader", "BufferedWriter", "RawIOBase")
WITHOUT_WITH = "an archive that is written into a buffer stands in a `with`, which puts it there at its end"
WITH_ADVICE = 'write `with zipfile.ZipFile(buffer, "w") as z:` with a buffer that a variable holds'
READ_INSIDE = "`{0}` holds the archive only after the `with` ends, so its block does not use `{0}`"
READ_ADVICE = "read `{0}` after the `with`"


def last_name(e: ast.expr) -> str:
    return (dotted_name(e) or "").rpartition(".")[2]


def opens_bytes(call: ast.Call) -> bool:
    mode = option(call, "mode", 1)
    return called_name(call) == "open" and mode is not None and "b" in (string_literal(mode) or "")


def option(call: ast.Call, name: str, position: int) -> ast.expr | None:
    return call.args[position] if len(call.args) > position else keyword_values(call).get(name)


def gives_buffer(e: ast.AST | None) -> bool:
    return isinstance(e, ast.Call) and (last_name(e.func) == BUFFERS[0] or opens_bytes(e))


def holds_buffer(annotation: ast.expr) -> bool:
    if isinstance(annotation, ast.Subscript):
        return last_name(annotation.value) == "IO" and named(annotation.slice, ("bytes",))
    return last_name(annotation) in BUFFERS


class ArchiveForms(Transformer):
    def __init__(self, errors: Diagnostics) -> None:
        self.errors = errors
        self.archives: dict[str, ast.expr] = {}
        self.buffers: set[str] = set()

    def visit_Module(self, node: ast.Module) -> ast.AST:
        for stmt in node.body:
            if not isinstance(stmt, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
                self.learn(walk(stmt))
        return self.generic_visit(node)

    def learn(self, nodes: Iterable[ast.AST]) -> None:
        for node in nodes:
            if isinstance(node, ast.arg) and node.annotation is not None:
                self.learn_annotated(node.arg, written_contract(node.annotation)[1])
            elif isinstance(node, ast.withitem) and isinstance(node.optional_vars, ast.Name):
                self.learn_value(node.optional_vars.id, node.context_expr)
            elif isinstance(node, ast.Assign) and (name := assigned_name(node)) is not None:
                self.learn_value(name, node.value)
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                self.learn_annotated(node.target.id, node.annotation)

    def learn_annotated(self, name: str, annotation: ast.expr) -> None:
        if reads_member(annotation, MODULE, ARCHIVE):
            self.archives[name] = annotation
        elif holds_buffer(annotation):
            self.buffers.add(name)

    def learn_value(self, name: str, value: ast.expr) -> None:
        if isinstance(value, ast.Call) and reads_member(value.func, MODULE, ARCHIVE):
            self.archives[name] = value.func
        elif gives_buffer(value):
            self.buffers.add(name)

    def visit_FunctionDef(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> ast.AST:
        around = self.archives, self.buffers
        self.archives, self.buffers = dict(self.archives), set(self.buffers)
        self.learn(walk(node))
        self.generic_visit(node)
        self.archives, self.buffers = around
        return node

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> ast.AST:
        return self.visit_FunctionDef(node)

    def buffered(self, call: ast.Call) -> ast.expr | None:
        file = option(call, "file", 0)
        return file if gives_buffer(file) or named(file, self.buffers) else None

    def part(self, owner: ast.expr, name: str, args: list[ast.expr], node: ast.Call) -> ast.Call:
        call = placed(ast.Call(part_of(copied(owner), name, node), args, node.keywords), node)
        write_as(call, node)
        return call

    def visit_With(self, node: ast.With) -> ast.With:
        for item in reversed(node.items):
            call, held = item.context_expr, item.optional_vars
            if not isinstance(call, ast.Call) or not reads_member(call.func, MODULE, ARCHIVE):
                continue
            buffer = self.buffered(call)
            if isinstance(buffer, ast.Name) and isinstance(held, ast.Name) and self.writes(call):
                self.check_unused(node, buffer.id)
                item.context_expr = self.part(call.func, "$from_buffer", call.args, call)
                node.body = [self.stored(node, call.func, held.id, buffer)]
        self.generic_visit(node)
        return node

    def writes(self, call: ast.Call) -> bool:
        mode = option(call, "mode", 1)
        return mode is not None and string_literal(mode) in WRITES

    def check_unused(self, node: ast.With, buffer: str) -> None:
        for use in names_of(node.body, buffer)[:1]:
            self.errors.unsupported(use, READ_INSIDE.format(buffer), READ_ADVICE.format(buffer))

    def stored(self, node: ast.With, owner: ast.expr, archive: str, buffer: ast.Name) -> ast.Try:
        given: list[ast.expr] = [loaded(archive, node), loaded(buffer.id, buffer)]
        put = placed(ast.Call(part_of(copied(owner), "$store_buffer", node), given, []), node)
        return placed(ast.Try(node.body, [], [], [placed(ast.Expr(put), node)]), node)

    def visit_Call(self, node: ast.Call) -> ast.Call:
        self.generic_visit(node)
        func = node.func
        if isinstance(func, ast.Attribute) and func.attr == "open" and named(func.value, self.archives):
            return self.part(self.archives[func.value.id], "$member", [func.value, *node.args], node)
        if reads_member(func, MODULE, TESTER) and self.tested(node):
            return self.part(func, "$of_buffer", node.args, node)
        if not reads_member(func, MODULE, ARCHIVE) or self.buffered(node) is None:
            return node
        mode = option(node, "mode", 1)
        if mode is not None and string_literal(mode) != READS:
            self.errors.unsupported(node, WITHOUT_WITH, WITH_ADVICE)
            return node
        return self.part(func, "$from_buffer", node.args, node)

    def tested(self, call: ast.Call) -> bool:
        file = option(call, "filename", 0)
        return gives_buffer(file) or named(file, self.buffers)


def lower_archives(tree: ast.Module, errors: Diagnostics) -> None:
    rewrites_module(tree, MODULE, (ARCHIVE, TESTER), ArchiveForms(errors), errors)
