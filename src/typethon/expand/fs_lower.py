import ast
from dataclasses import dataclass

from typethon.diagnostics.errors import Diagnostics
from typethon.syntax.arguments import defaults_to_none
from typethon.syntax.astutil import (
    assigned_target,
    called,
    called_method,
    called_name,
    loaded,
    method_call,
    named,
    nodes_in,
    part_of,
    placed,
    plain_items,
    plain_names,
    replaced_in,
    write_as,
)
from typethon.syntax.import_forms import imports_module, unfold_imports
from typethon.syntax.walk import Transformer, copied, walk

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


def defines_open(tree: ast.Module) -> bool:
    return any(isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef) and n.name == "open" for n in walk(tree))


def named_method(e: ast.expr) -> tuple[ast.Name, str] | None:
    called_on = method_call(e)
    owner = None if called_on is None else called_on[1].value
    return (owner, called_on[1].attr) if called_on is not None and isinstance(owner, ast.Name) else None


def csv_call(e: ast.expr) -> str | None:
    found = named_method(e)
    return found[1] if found is not None and found[0].id == CSV else None


def is_buffer(e: ast.expr | None) -> bool:
    found = e.func if isinstance(e, ast.Call) else e
    return isinstance(found, ast.Attribute) and found.attr == "StringIO" and named(found.value, ("io",))


def made_buffer(e: ast.expr) -> bool:
    return isinstance(e, ast.Call) and is_buffer(e)


def is_open_call(e: ast.expr) -> bool:
    return called_name(e) == "open" or is_buffer(e)


def is_stream(e: ast.expr) -> bool:
    return isinstance(e, ast.Attribute) and isinstance(e.value, ast.Name) and e.value.id == "sys" and e.attr in STREAMS


def counted_readers(func: ast.AST) -> set[str]:
    reads = [n.value for n in walk(func) if isinstance(n, ast.Attribute) and n.attr == "line_num"]
    return set(plain_names(reads))


def csv_function(name: str, args: list[ast.expr], at: ast.AST) -> ast.Call:
    return called_method(part_of(loaded(CSV, at), "writer", at), name, args, at)


class FileLowering(Transformer):
    def __init__(self, errors: Diagnostics, paths: bool) -> None:
        self.errors = errors
        self.paths = paths
        self.files: set[str] = set()
        self.writers: dict[str, CsvFile] = {}
        self.readers: set[str] = set()
        self.counted: set[str] = set()

    def is_file(self, e: ast.expr) -> bool:
        return (isinstance(e, ast.Name) and e.id in self.files) or is_stream(e)

    def scoped(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> ast.AST:
        saved = (self.files, self.writers, self.readers, self.counted)
        self.files, self.writers = {a.arg for a in node.args.args if is_buffer(a.annotation)}, {}
        self.readers, self.counted = set(), counted_readers(node)
        self.generic_visit(node)
        self.files, self.writers, self.readers, self.counted = saved
        return node

    def visit_Attribute(self, node: ast.Attribute) -> ast.AST:
        self.generic_visit(node)
        if node.attr != "fieldnames" or not named(node.value, self.readers & self.counted):
            return node
        return self.asked(node.value, "header", node)

    def asked(self, reader: ast.expr, method: str, at: ast.expr) -> ast.Call:
        made = called_method(reader, method, [], at)
        write_as(made, at)
        return made

    def visit_For(self, node: ast.For) -> ast.AST:
        node.iter = self.visit(node.iter)
        reader = node.iter
        inside = {n.id for n in nodes_in(node.body) if isinstance(n, ast.Name)}
        looped = named(reader, self.readers) and reader.id in inside
        node.body, node.orelse = replaced_in(node.body, self), replaced_in(node.orelse, self)
        if not looped:
            return node
        take = placed(ast.Assign([node.target], self.asked(reader, "following", reader)), node.target)
        more = self.asked(copied(reader), "more", reader)
        return placed(ast.While(more, [take, *node.body], node.orelse), node)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.AST:
        return self.scoped(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> ast.AST:
        return self.scoped(node)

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
        if called_name(node) == "next" and node.args and named(node.args[0], self.readers):
            return self.taken(node)
        return node

    def taken(self, node: ast.Call) -> ast.Call:
        if len(node.args) == 1:
            return self.asked(node.args[0], "following", node)
        if defaults_to_none(node):
            return self.asked(node.args[0], "step", node)
        message = "`next` of a `csv` reader takes `None` as its default"
        self.errors.unsupported(node, message, "write `next(reader, None)`")
        return node

    def opened(self, node: ast.Call, func: ast.Attribute) -> ast.Call:
        made = called("open", [func.value, *node.args], node)
        made.keywords = node.keywords
        write_as(made, node)
        return made

    def options(self, node: ast.Call, name: str) -> None:
        if len(node.args) > POSITIONAL[name]:
            advice = "write `delimiter=...` and the others"
            self.errors.unsupported(node, f"`csv.{name}` takes its options by keyword", advice)
        for kw in node.keywords:
            value = kw.value
            if kw.arg == "quoting" and isinstance(value, ast.Attribute) and value.attr == NONNUMERIC:
                advice = "use `QUOTE_MINIMAL` or `QUOTE_ALL`"
                self.errors.unsupported(value, "`QUOTE_NONNUMERIC` is not supported", advice)

    def reading(self, node: ast.Call) -> ast.Call:
        name = csv_call(node)
        assert name is not None
        self.options(node, name)
        if node.args and (self.is_file(node.args[0]) or made_buffer(node.args[0])):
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
        if kind == "DictReader" or (kind == "reader" and target.id in self.counted):
            self.readers.add(target.id)
        if kind == "reader" and target.id in self.counted and isinstance(node.value, ast.Call):
            self.numbered(node.value)
        if kind in WRITERS and isinstance(node.value, ast.Call):
            self.writer(node.value, target.id, kind)
        return node

    def numbered(self, call: ast.Call) -> None:
        func = part_of(call.func, "numbered", call.func)
        write_as(func, call.func)
        call.func = func

    def writer(self, call: ast.Call, name: str, kind: str | None) -> None:
        assert kind is not None
        self.options(call, kind)
        if call.args and made_buffer(call.args[0]):
            message = f"the text this `csv.{kind}` writes can be read only through a variable that holds the buffer"
            self.errors.unsupported(call.args[0], message, "write `buffer = io.StringIO()` first and pass `buffer`")
            return
        if not call.args or not self.is_file(call.args[0]):
            message = f"`csv.{kind}` writes to a file made by `open(...)` in the same function"
            self.errors.unsupported(call, message, "open it here")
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
        out = called_method(copied(self.writers[owner.id].file), "write", [text], node)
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
    unfold_imports(tree, CSV, CSV_NAMES)
    if paths or imports_module(tree, CSV):
        FileLowering(errors, paths).visit(tree)
