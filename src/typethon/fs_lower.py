import ast
import copy
from dataclasses import dataclass
from typing import TypeGuard

from typethon.astutil import (
    assigned_target,
    bound_in,
    called,
    called_method,
    called_name,
    defines,
    loaded,
    method_call,
    part_of,
    placed,
    plain_items,
    replaced_in,
    write_as,
)
from typethon.codes import Code
from typethon.errors import Diagnostics, error_at, help_only

CSV = "csv"
STREAMS = ("stdin", "stdout", "stderr")
READERS = ("reader", "DictReader")
WRITERS = ("writer", "DictWriter")
CSV_NAMES = {
    *READERS,
    *WRITERS,
    "Error",
    "QUOTE_MINIMAL",
    "QUOTE_ALL",
    "QUOTE_NONNUMERIC",
    "QUOTE_NONE",
}
POSITIONAL = {"reader": 1, "writer": 1, "DictReader": 2, "DictWriter": 2}
NONNUMERIC = "QUOTE_NONNUMERIC"


@dataclass(frozen=True)
class CsvFile:
    file: ast.expr
    keyed: bool


def imports_module(tree: ast.Module, module: str) -> bool:
    plain = {a.name for s in tree.body if isinstance(s, ast.Import) for a in s.names}
    return module in plain | {s.module for s in tree.body if isinstance(s, ast.ImportFrom)}


def defines_open(tree: ast.Module) -> bool:
    return any(isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef) and n.name == "open" for n in ast.walk(tree))


def named_method(e: ast.expr) -> tuple[ast.Name, str] | None:
    called_on = method_call(e)
    owner = None if called_on is None else called_on[1].value
    return (owner, called_on[1].attr) if called_on is not None and isinstance(owner, ast.Name) else None


def csv_call(e: ast.expr) -> str | None:
    found = named_method(e)
    return found[1] if found is not None and found[0].id == CSV else None


def is_open_call(e: ast.expr) -> bool:
    return called_name(e) == "open"


def is_stream(e: ast.expr) -> bool:
    return isinstance(e, ast.Attribute) and isinstance(e.value, ast.Name) and e.value.id == "sys" and e.attr in STREAMS


def csv_function(name: str, args: list[ast.expr], at: ast.AST) -> ast.Call:
    return called_method(part_of(loaded(CSV, at), "writer", at), name, args, at)


def bound_names(tree: ast.Module) -> set[str]:
    made = {n.name for n in ast.walk(tree) if defines(n)}
    return made.union(*bound_in(tree))


def converts(stmt: ast.stmt) -> TypeGuard[ast.ImportFrom]:
    if not isinstance(stmt, ast.ImportFrom) or stmt.module != CSV or stmt.level != 0:
        return False
    return all(a.asname is None and a.name in CSV_NAMES for a in stmt.names)


def from_csv(tree: ast.Module) -> set[str]:
    names: set[str] = set()
    has_import = any(isinstance(s, ast.Import) and any(a.name == CSV for a in s.names) for s in tree.body)
    body: list[ast.stmt] = []
    for stmt in tree.body:
        if not converts(stmt):
            body.append(stmt)
            continue
        names |= {a.name for a in stmt.names}
        if not has_import:
            body.append(placed(ast.Import([ast.alias(CSV)]), stmt))
            has_import = True
    tree.body = body
    return names - bound_names(tree)


class FileLowering(ast.NodeTransformer):
    def __init__(self, errors: Diagnostics, paths: bool, imported: set[str]) -> None:
        self.errors = errors
        self.paths = paths
        self.imported = imported
        self.files: set[str] = set()
        self.writers: dict[str, CsvFile] = {}

    def refuse(self, at: ast.AST, message: str, advice: str) -> None:
        with self.errors.within():
            raise error_at(at, Code.UNSUPPORTED_SYNTAX, message, help_only(advice))

    def is_file(self, e: ast.expr) -> bool:
        return (isinstance(e, ast.Name) and e.id in self.files) or is_stream(e)

    def scoped(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> ast.AST:
        saved = (self.files, self.writers)
        self.files, self.writers = set(), {}
        self.generic_visit(node)
        self.files, self.writers = saved
        return node

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.AST:
        return self.scoped(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> ast.AST:
        return self.scoped(node)

    def visit_Name(self, node: ast.Name) -> ast.AST:
        if isinstance(node.ctx, ast.Load) and node.id in self.imported:
            return part_of(loaded(CSV, node), node.id, node)
        return node

    def visit_With(self, node: ast.With) -> ast.AST:
        node.items = [self.visit(item) for item in node.items]
        for item in node.items:
            if isinstance(item.optional_vars, ast.Name) and is_open_call(item.context_expr):
                self.files.add(item.optional_vars.id)
        node.body = replaced_in(node.body, self)
        return node

    def visit_Call(self, node: ast.Call) -> ast.AST:
        self.generic_visit(node)
        if self.paths and isinstance(node.func, ast.Attribute) and node.func.attr == "open":
            return self.opened(node, node.func)
        if csv_call(node) in READERS:
            return self.reading(node)
        return node

    def opened(self, node: ast.Call, func: ast.Attribute) -> ast.Call:
        made = called("open", [func.value, *node.args], node)
        made.keywords = node.keywords
        write_as(made, node)
        return made

    def options(self, node: ast.Call, name: str) -> None:
        if len(node.args) > POSITIONAL[name]:
            self.refuse(node, f"`csv.{name}` takes its options by keyword", "write `delimiter=...` and the others")
        for kw in node.keywords:
            value = kw.value
            if kw.arg == "quoting" and isinstance(value, ast.Attribute) and value.attr == NONNUMERIC:
                self.refuse(value, "`QUOTE_NONNUMERIC` is not supported", "use `QUOTE_MINIMAL` or `QUOTE_ALL`")

    def reading(self, node: ast.Call) -> ast.Call:
        name = csv_call(node)
        assert name is not None
        self.options(node, name)
        if node.args and self.is_file(node.args[0]):
            first = node.args[0]
            lines = called_method(first, "readlines", [], first)
            write_as(lines, first)
            node.args[0] = lines
        return node

    def visit_Assign(self, node: ast.Assign) -> ast.AST:
        self.generic_visit(node)
        target = assigned_target(node)
        if not isinstance(target, ast.Name):
            return node
        if is_open_call(node.value):
            self.files.add(target.id)
        kind = csv_call(node.value)
        if kind in WRITERS and isinstance(node.value, ast.Call):
            self.writer(node.value, target.id, kind)
        return node

    def writer(self, call: ast.Call, name: str, kind: str | None) -> None:
        assert kind is not None
        self.options(call, kind)
        if not call.args or not self.is_file(call.args[0]):
            self.refuse(call, f"`csv.{kind}` writes to a file made by `open(...)` in the same function", "open it here")
            return
        self.writers[name] = CsvFile(call.args[0], kind == "DictWriter")
        call.args = call.args[1:]

    def visit_Expr(self, node: ast.Expr) -> ast.AST:
        self.generic_visit(node)
        call, found = node.value, named_method(node.value)
        if found is None or not isinstance(call, ast.Call) or found[0].id not in self.writers:
            return node
        owner, method = found
        text = self.formatted(call, owner, self.writers[owner.id], method)
        if text is None:
            return node
        out = called_method(copy.deepcopy(self.writers[owner.id].file), "write", [text], node)
        write_as(out, call)
        return placed(ast.Expr(out), node)

    def formatted(self, call: ast.Call, owner: ast.Name, target: CsvFile, method: str) -> ast.expr | None:
        writer = loaded(owner.id, call)
        if method == "writeheader" and target.keyed and not call.args:
            return csv_function("header", [writer], call)
        if len(call.args) != 1 or call.keywords:
            return None
        if method == "writerow":
            made = call.args[0] if target.keyed else self.cells(call.args[0])
            return csv_function("dict" if target.keyed else "row", [writer, made], call)
        if method == "writerows":
            return self.table(call, writer, target)
        return None

    def table(self, call: ast.Call, writer: ast.Name, target: CsvFile) -> ast.expr:
        rows = call.args[0]
        made = rows if target.keyed else csv_function("table", [rows], call)
        return csv_function("dicts" if target.keyed else "rows", [writer, made], call)

    def cells(self, row: ast.expr) -> ast.expr:
        items = plain_items(row)
        if items is not None:
            return placed(ast.List([csv_function("cell", [e], e) for e in items], ast.Load()), row)
        return csv_function("cells", [row], row)


def lower_files(tree: ast.Module, errors: Diagnostics) -> None:
    paths = imports_module(tree, "pathlib") and not defines_open(tree)
    imported = from_csv(tree)
    if paths or imports_module(tree, CSV):
        FileLowering(errors, paths, imported).visit(tree)
