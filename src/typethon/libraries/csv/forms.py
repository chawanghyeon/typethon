import ast
from collections.abc import Iterator
from dataclasses import dataclass
from itertools import count

from typethon.diagnostics.errors import Diagnostics
from typethon.syntax.arguments import defaults_to_none
from typethon.syntax.astutil import placed, write_as
from typethon.syntax.calls import call_args, called_name, called_on, method_call, sole_argument, visit_arguments
from typethon.syntax.comprehensions import each_of, items_written
from typethon.syntax.contracts import written_contract
from typethon.syntax.expressions import is_held, is_none, named, plain_items
from typethon.syntax.import_forms import (
    imports_module,
    module_named,
    reads_member,
    reads_module,
    unfold_imports,
)
from typethon.syntax.names import plain_names
from typethon.syntax.new_nodes import as_list, assigning, called_method, loaded, part_of, store_name, written_call
from typethon.syntax.scopes import names_held_in
from typethon.syntax.statements import assigned_target, replaced_in
from typethon.syntax.walk import Transformer, copied, nodes_in, walk

CSV = "csv"
STREAMS = ("stdin", "stdout", "stderr")
READERS = ("reader", "DictReader")
WRITERS = ("writer", "DictWriter")
FILE_TYPES = ("TextIO", "StringIO")
TEMPFILE, TEMPORARY = "tempfile", ("NamedTemporaryFile", "TemporaryFile")
OPENERS = (("codecs", "open"), *((TEMPFILE, name) for name in TEMPORARY))
CSV_NAMES = {
    *READERS,
    *WRITERS,
    "Error",
    "field_size_limit",
    "QUOTE_MINIMAL",
    "QUOTE_ALL",
    "QUOTE_NONNUMERIC",
    "QUOTE_NONE",
}
POSITIONAL = {"reader": 1, "writer": 1, "DictReader": 2, "DictWriter": 2}
NONNUMERIC = "QUOTE_NONNUMERIC"
ONE_ROW = ("writerow", "writeheader")
MANY_ROWS = "writerows"
KEPT = "a `csv` writer stays in the function that makes it"
KEPT_ADVICE = "give the other function the file, as `out: inout[TextIO]`, and write `w = csv.writer(out)` there"
CALLED_ADVICE = "write `w.writerow(row)`, and `w.writerows(rows)` as a statement of its own"
TAKEN = {"writerow": "one row", MANY_ROWS: "the rows", "writeheader": "no argument"}
NO_HEADER = "`csv.writer` has no `writeheader`"
KEY, CELL, ROW, WRITER = "$csv_key", "$csv_cell", "$csv_row", "$csv_writer"
HEADER_ADVICE = "write the names with `w.writerow([...])`, or make the writer with `csv.DictWriter`"


@dataclass(frozen=True)
class CsvFile:
    file: ast.expr
    keyed: bool


def named_method(e: ast.expr) -> tuple[ast.Name, str] | None:
    called_on = method_call(e)
    owner = None if called_on is None else called_on[1].value
    return (owner, called_on[1].attr) if called_on is not None and isinstance(owner, ast.Name) else None


def csv_call(e: ast.expr) -> str | None:
    found = named_method(e)
    return found[1] if found is not None and reads_module(found[0], CSV) else None


def is_buffer(e: ast.expr | None) -> bool:
    found = e.func if isinstance(e, ast.Call) else e
    return found is not None and reads_member(found, "io", "StringIO")


def is_file_type(ann: ast.expr | None) -> bool:
    held = None if ann is None else written_contract(ann)[1]
    return held is not None and any(reads_member(held, "io", name) for name in FILE_TYPES)


def named_type(ann: ast.expr) -> ast.expr:
    held = written_contract(ann)[1]
    return held.value if isinstance(held, ast.Subscript) else held


def is_writer_type(ann: ast.expr) -> bool:
    return any(reads_member(named_type(ann), CSV, name) for name in WRITERS)


def made_buffer(e: ast.expr) -> bool:
    return isinstance(e, ast.Call) and is_buffer(e)


def is_open_call(e: ast.expr) -> bool:
    if isinstance(e, ast.Call) and any(reads_member(e.func, *opener) for opener in OPENERS):
        return True
    return called_name(e) == "open" or is_buffer(e)


def is_stream(e: ast.expr) -> bool:
    return isinstance(e, ast.Attribute) and reads_module(e.value, "sys") and e.attr in STREAMS


def counted_readers(func: ast.AST) -> set[str]:
    reads = [n.value for n in walk(func) if isinstance(n, ast.Attribute) and n.attr == "line_num"]
    return set(plain_names(reads))


def csv_function(name: str, args: list[ast.expr], at: ast.AST) -> ast.Call:
    return called_method(part_of(module_named(CSV, at), "writer", at), f"${name}", args, at)


def last_name(e: ast.expr | None) -> str:
    return e.id if isinstance(e, ast.Name) else e.attr if isinstance(e, ast.Attribute) else ""


def declared(tree: ast.Module) -> Iterator[tuple[str, ast.expr | None, ast.expr | None]]:
    for n in walk(tree):
        if isinstance(n, ast.arg):
            yield n.arg, n.annotation, None
        elif isinstance(n, ast.AnnAssign):
            yield last_name(n.target), n.annotation, n.value
        elif isinstance(n, ast.Assign):
            yield last_name(assigned_target(n)), None, n.value


def tuple_names(tree: ast.Module) -> set[str]:
    typed = {name for name, ann, _ in declared(tree) if ann is not None and named(named_type(ann), ("tuple",))}
    return (typed | {name for name, _, value in declared(tree) if isinstance(value, ast.Tuple)}) - {""}


def file_fields(tree: ast.Module) -> set[str]:
    kinds = [(name, is_file_type(ann)) for name, ann, _ in declared(tree) if ann is not None]
    return {name for name, held in kinds if held} - {name for name, held in kinds if not held}


def file_makers(tree: ast.Module) -> set[str]:
    return {s.name for s in tree.body if isinstance(s, ast.FunctionDef) and is_file_type(s.returns)}


def cell(e: ast.expr) -> ast.expr:
    return placed(ast.Constant(""), e) if is_none(e) else csv_function("cell", [e], e)


class CsvForms(Transformer):
    def __init__(self, tree: ast.Module, errors: Diagnostics) -> None:
        self.errors = errors
        self.tuples = tuple_names(tree)
        self.fields = file_fields(tree)
        self.makers = file_makers(tree)
        self.made: set[ast.Call] = set()
        self.files: set[str] = set()
        self.writers: dict[str, CsvFile] = {}
        self.readers: set[str] = set()
        self.counted: set[str] = set()
        self.numbers = count()

    def is_file(self, e: ast.expr) -> bool:
        if isinstance(e, ast.IfExp):
            return self.is_file(e.body) and self.is_file(e.orelse)
        if isinstance(e, ast.Attribute):
            return is_stream(e) or (e.attr in self.fields and is_held(e))
        return named(e, self.files) or is_open_call(e) or called_name(e) in self.makers

    def scoped(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> ast.AST:
        saved = (self.files, self.writers, self.readers, self.counted)
        given = [*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs]
        for ann in (*(a.annotation for a in given), node.returns):
            if ann is not None and is_writer_type(ann):
                self.errors.unsupported(ann, KEPT, KEPT_ADVICE)
        hidden = names_held_in(node)
        self.files = (self.files - hidden) | {a.arg for a in given if is_file_type(a.annotation)}
        self.writers = {name: w for name, w in self.writers.items() if not hidden & {name, *plain_names(walk(w.file))}}
        self.readers, self.counted = set(), counted_readers(node)
        self.generic_visit(node)
        self.files, self.writers, self.readers, self.counted = saved
        return node

    def visit_Name(self, node: ast.Name) -> ast.AST:
        if isinstance(node.ctx, ast.Load) and node.id in self.writers:
            self.errors.unsupported(node, KEPT, KEPT_ADVICE)
        return node

    def visit_Attribute(self, node: ast.Attribute) -> ast.AST:
        if named(node.value, self.writers):
            if node.attr in TAKEN:
                self.refuse_method(node, self.writers[node.value.id].keyed)
            return node
        self.generic_visit(node)
        if node.attr != "fieldnames" or not named(node.value, self.readers & self.counted):
            return node
        return self.asked(node.value, "$header", node)

    def refuse_method(self, node: ast.Attribute, keyed: bool) -> None:
        if node.attr == "writeheader" and not keyed:
            self.errors.unsupported(node, NO_HEADER, HEADER_ADVICE)
            return
        message = f"`{node.attr}` of a `csv` writer is called where it stands, with {TAKEN[node.attr]}"
        self.errors.unsupported(node, message, CALLED_ADVICE)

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
        take = placed(ast.Assign([node.target], self.asked(reader, "$following", reader)), node.target)
        more = self.asked(copied(reader), "$more", reader)
        return placed(ast.While(more, [take, *node.body], node.orelse), node)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.AST:
        return self.scoped(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> ast.AST:
        return self.scoped(node)

    def visit_With(self, node: ast.With) -> ast.AST:
        node.items = [self.visit(item) for item in node.items]
        for item in node.items:
            if isinstance(item.optional_vars, ast.Name) and self.is_file(item.context_expr):
                self.files.add(item.optional_vars.id)
        node.body = replaced_in(node.body, self)
        return node

    def visit_Call(self, node: ast.Call) -> ast.AST:
        if isinstance(node.func, ast.Attribute) and node.func.attr in ONE_ROW:
            made = self.written(node, node.func)
            if made is not None:
                return made
        self.generic_visit(node)
        if csv_call(node) in READERS:
            return self.reading(node)
        if called_name(node) == "next" and node.args and named(node.args[0], self.readers):
            return self.taken(node)
        return node

    def taken(self, node: ast.Call) -> ast.Call:
        if len(node.args) == 1:
            return self.asked(node.args[0], "$following", node)
        if defaults_to_none(node):
            return self.asked(node.args[0], "$step", node)
        message = "`next` of a `csv` reader takes `None` as its default"
        self.errors.unsupported(node, message, "write `next(reader, None)`")
        return node

    def options(self, node: ast.Call, name: str) -> None:
        if len(node.args) > POSITIONAL[name]:
            advice = "write `delimiter=...` and the others"
            self.errors.unsupported(node, f"`csv.{name}` takes its options by keyword", advice)
        for kw in node.keywords:
            value = kw.value
            if kw.arg == "quoting" and isinstance(value, ast.Attribute) and value.attr == NONNUMERIC:
                advice = "use `QUOTE_MINIMAL` or `QUOTE_ALL`"
                self.errors.unsupported(value, "`QUOTE_NONNUMERIC` is not supported", advice)

    def list_names(self, node: ast.Call, name: str) -> None:
        if name in ("DictReader", "DictWriter"):
            node.args[1:2] = [self.listed(e, name) for e in node.args[1:2]]
            for kw in node.keywords:
                kw.value = self.listed(kw.value, name) if kw.arg == "fieldnames" else kw.value

    def listed(self, e: ast.expr, name: str) -> ast.expr:
        if isinstance(e, ast.Tuple):
            return as_list(e)
        if isinstance(e, ast.List | ast.ListComp | ast.Starred):
            return e
        several = last_name(e) in (*self.tuples, "_fields") or called_on(e, "keys") is not None
        return written_call("list", [e], e) if several or name == "DictWriter" else e

    def reading(self, node: ast.Call) -> ast.Call:
        name = csv_call(node)
        assert name is not None
        self.options(node, name)
        self.list_names(node, name)
        if node.args and self.is_file(node.args[0]):
            node.args[0] = self.lines_of(node.args[0])
        return node

    def lines_of(self, file: ast.expr) -> ast.expr:
        if isinstance(file, ast.IfExp):
            return placed(ast.IfExp(file.test, self.lines_of(file.body), self.lines_of(file.orelse)), file)
        lines = called_method(file, "readlines", [], file)
        write_as(lines, file)
        return lines

    def visit_AnnAssign(self, node: ast.AnnAssign) -> ast.AST:
        value = node.value
        if value is not None and csv_call(value) in WRITERS and isinstance(node.target, ast.Name):
            return self.visit_Assign(placed(ast.Assign([node.target], value), node))
        self.generic_visit(node)
        if isinstance(node.target, ast.Name) and is_file_type(node.annotation):
            self.files.add(node.target.id)
        return node

    def visit_Assign(self, node: ast.Assign) -> ast.AST:
        self.generic_visit(node)
        target = assigned_target(node)
        if not isinstance(target, ast.Name):
            return node
        if self.is_file(node.value):
            self.files.add(target.id)
        kind = csv_call(node.value)
        if kind == "DictReader" or (kind == "reader" and target.id in self.counted):
            self.readers.add(target.id)
        if kind == "reader" and target.id in self.counted and isinstance(node.value, ast.Call):
            self.numbered(node.value)
        held = self.writer(node.value, kind) if isinstance(node.value, ast.Call) else None
        if held is not None:
            self.writers[target.id] = held
        return node

    def numbered(self, call: ast.Call) -> None:
        func = part_of(call.func, "$numbered", call.func)
        write_as(func, call.func)
        call.func = func

    def writer(self, call: ast.Call, kind: str | None) -> CsvFile | None:
        if kind not in WRITERS:
            return None
        self.made.add(call)
        self.options(call, kind)
        self.list_names(call, kind)
        if call.args and made_buffer(call.args[0]):
            message = f"the text this `csv.{kind}` writes can be read only through a variable that holds the buffer"
            self.errors.unsupported(call.args[0], message, "write `buffer = io.StringIO()` first and pass `buffer`")
            return None
        if not call.args or not is_held(call.args[0]):
            message = f"`csv.{kind}` writes to a file that a variable or a field holds"
            self.errors.unsupported(call, message, "write `with open(...) as f:` first and pass `f`")
            return None
        return CsvFile(call.args.pop(0), kind == "DictWriter")

    def visit_Expr(self, node: ast.Expr) -> ast.stmt | list[ast.stmt]:
        call = method_call(node.value)
        target = self.target_given(*call) if call is not None and call[1].attr == MANY_ROWS else None
        if call is None or target is None:
            self.generic_visit(node)
            return node
        return self.each_row(call[0], *target)

    def each_row(self, call: ast.Call, writer: ast.expr, held: CsvFile) -> list[ast.stmt]:
        rows, number = call.args[0], next(self.numbers)
        steps: list[ast.stmt] = []
        if isinstance(writer, ast.Call):
            steps.append(assigning(f"{WRITER}{number}", writer, writer))
            writer = loaded(f"{WRITER}{number}", writer)
        text = self.line(call, writer, loaded(f"{ROW}{number}", rows), held.keyed)
        body: list[ast.stmt] = [placed(ast.Expr(self.put(call, held, text)), call)]
        return [*steps, placed(ast.For(store_name(f"{ROW}{number}", rows), rows, body, []), call)]

    def written(self, call: ast.Call, func: ast.Attribute) -> ast.expr | None:
        target = self.target_given(call, func)
        return None if target is None else self.one_row(call, func.attr, *target)

    def one_row(self, call: ast.Call, method: str, writer: ast.expr, held: CsvFile) -> ast.expr | None:
        if method == "writerow":
            return self.put(call, held, self.line(call, writer, items_written(call.args[0]), held.keyed))
        return self.put(call, held, csv_function("header", [writer], call)) if held.keyed else None

    def put(self, call: ast.Call, held: CsvFile, text: ast.expr) -> ast.expr:
        out = called_method(copied(held.file), "write", [text], call)
        write_as(out, call)
        return out

    def target_given(self, call: ast.Call, func: ast.Attribute) -> tuple[ast.expr, CsvFile] | None:
        fits = not call_args(call) if func.attr == "writeheader" else sole_argument(call) is not None
        target = self.target_of(func.value) if fits else None
        if target is not None:
            visit_arguments(self, call)
        return target

    def target_of(self, e: ast.expr) -> tuple[ast.expr, CsvFile] | None:
        held = self.writers.get(e.id) if isinstance(e, ast.Name) else None
        if isinstance(e, ast.Call) and csv_call(e) in WRITERS:
            visit_arguments(self, e)
            held = self.writer(e, csv_call(e))
        return None if held is None else (e, held)

    def line(self, call: ast.Call, writer: ast.expr, row: ast.expr, keyed: bool) -> ast.expr:
        made = self.each_cell(row, True) if keyed else self.cells(row)
        return csv_function("dict" if keyed else "row", [writer, made], call)

    def cells(self, row: ast.expr) -> ast.expr:
        items = plain_items(row)
        if items is not None:
            return placed(ast.List([cell(e) for e in items], ast.Load()), row)
        return self.each_cell(row, False)

    def each_cell(self, row: ast.expr, keyed: bool) -> ast.expr:
        if not keyed:
            return placed(ast.ListComp(cell(loaded(CELL, row)), [each_of(CELL, row, row)]), row)
        if isinstance(row, ast.Dict) and None not in row.keys:
            row.values = [*map(cell, row.values)]
            return row
        pair = placed(ast.Tuple([store_name(KEY, row), store_name(CELL, row)], ast.Store()), row)
        loop = ast.comprehension(pair, called_method(row, "items", [], row), [], 0)
        return placed(ast.DictComp(loaded(KEY, row), cell(loaded(CELL, row)), [loop]), row)

    def refuse_kept(self, tree: ast.Module) -> None:
        for n in walk(tree):
            if isinstance(n, ast.Call) and csv_call(n) in WRITERS and n not in self.made:
                self.errors.unsupported(n, KEPT, KEPT_ADVICE)


def lower_csv(tree: ast.Module, errors: Diagnostics) -> None:
    unfold_imports(tree, CSV, CSV_NAMES, errors)
    if imports_module(tree, CSV):
        unfold_imports(tree, TEMPFILE, TEMPORARY, errors)
        forms = CsvForms(tree, errors)
        forms.visit(tree)
        forms.refuse_kept(tree)
