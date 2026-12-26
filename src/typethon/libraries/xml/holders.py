import ast
from collections.abc import Generator, Iterable
from contextlib import contextmanager
from dataclasses import dataclass, field

from typethon.syntax.annotation_parts import annotation_members, last_name
from typethon.syntax.calls import calls_builtin, sole_arg
from typethon.syntax.contracts import written_contract
from typethon.syntax.expressions import takes_slice
from typethon.syntax.import_forms import imported_path
from typethon.syntax.imports import imports_in
from typethon.syntax.walk import own_nodes, walk

MODULE = "xml.etree.ElementTree"
KINDS = ("Element", "ElementTree")
PARSERS = ("parse", "fromstring", "XML")
MAKERS = frozenset({*KINDS, *PARSERS, "fromstringlist", "SubElement", "Comment", "ProcessingInstruction", "PI"})
WALKS = {"iter": "$spots_in", "iterfind": "$spots_of", "findall": "$spots_of"}
FIELDS = ("tag", "text", "tail", "attrib")
OPENERS = ("open", "BytesIO", "StringIO", "urlopen")
STREAMS = ("BytesIO", "StringIO", "BinaryIO", "TextIO", "TextIOWrapper", "BufferedReader", "BufferedWriter")
STANDARD = ("stdin", "stdout", "stderr", "buffer")
LISTED = ("list", "tuple", "sorted", "reversed")
Definition = ast.FunctionDef | ast.AsyncFunctionDef


@dataclass
class Known:
    elements: set[str] = field(default_factory=set)
    lists: set[str] = field(default_factory=set)
    streams: set[str] = field(default_factory=set)

    def without(self, names: set[str]) -> "Known":
        return Known(self.elements - names, self.lists - names, self.streams - names)

    def size(self) -> int:
        return len(self.elements) + len(self.lists) + len(self.streams)


def parameters(node: Definition) -> set[str]:
    return {a.arg for a in walk(node.args) if isinstance(a, ast.arg)}


class Holders:
    def __init__(self, tree: ast.Module) -> None:
        imports = imports_in(tree)
        self.imported = {i.path: i.qualified for i in imports if i.absolute and i.module == MODULE}
        self.modules = {i.local for i in imports if i.whole}
        self.patterns = any(i.module == "re" for i in imports)
        self.names, self.attributes, self.results = Known(), Known(), Known()
        classes = [n for n in walk(tree) if isinstance(n, ast.ClassDef)]
        self.methods = {s.name for c in classes for s in c.body if isinstance(s, Definition)}
        functions = [n for n in walk(tree) if isinstance(n, Definition)]
        for function in functions:
            if function.returns is not None:
                self.learn_annotated(self.results, function.name, function.returns)
        for stmt in [s for c in classes for s in c.body if isinstance(s, ast.AnnAssign)]:
            self.learn_annotated(self.attributes, last_name(stmt.target) or "", stmt.annotation)
        size = -1
        while size != self.attributes.size():
            size = self.attributes.size()
            self.learn(own_nodes(tree))
            for function in functions:
                with self.within(function):
                    pass

    @contextmanager
    def within(self, function: Definition) -> Generator[None]:
        around = self.names
        self.names = around.without(parameters(function))
        size, nodes = -1, own_nodes(function)
        while size != self.names.size():
            size = self.names.size()
            self.learn(nodes)
        try:
            yield
        finally:
            self.names = around

    def member(self, e: ast.expr) -> str:
        path = imported_path(e, self.imported) or ""
        return path.removeprefix(f"{MODULE}.") if path.startswith(f"{MODULE}.") else ""

    def learn(self, nodes: Iterable[ast.AST]) -> None:
        for node in nodes:
            if isinstance(node, ast.arg) and node.annotation is not None:
                self.learn_annotated(self.names, node.arg, written_contract(node.annotation)[1])
            elif isinstance(node, ast.AnnAssign):
                self.learn_annotated(self.table(node.target), last_name(node.target) or "", node.annotation)
            elif isinstance(node, ast.For | ast.comprehension):
                self.learn_loop(node.target, node.iter)
            else:
                self.learn_stored(node)

    def learn_stored(self, node: ast.AST) -> None:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                self.learn_value(target, node.value)
        elif isinstance(node, ast.NamedExpr):
            self.learn_value(node.target, node.value)
        elif isinstance(node, ast.withitem) and node.optional_vars is not None:
            self.learn_value(node.optional_vars, node.context_expr)

    def table(self, place: ast.expr) -> Known:
        return self.names if isinstance(place, ast.Name) else self.attributes

    def learn_annotated(self, table: Known, name: str, annotation: ast.expr) -> None:
        members = annotation_members(annotation)
        if any(self.member(m) in KINDS for m in members):
            table.elements.add(name)
        elif any(isinstance(n, ast.expr) and self.member(n) in KINDS for m in members for n in walk(m)):
            table.lists.add(name)
        elif any(self.is_stream_type(m) for m in members):
            table.streams.add(name)

    def is_stream_type(self, e: ast.expr) -> bool:
        return last_name(e.value) == "IO" if isinstance(e, ast.Subscript) else last_name(e) in STREAMS

    def learn_value(self, target: ast.expr, value: ast.expr) -> None:
        name = last_name(target)
        if name is None:
            return
        if self.gives_element(value):
            self.table(target).elements.add(name)
        elif self.gives_list(value):
            self.table(target).lists.add(name)
        elif self.gives_stream(value):
            self.table(target).streams.add(name)

    def learn_loop(self, target: ast.expr, source: ast.expr) -> None:
        if calls_builtin(source, "enumerate") and isinstance(target, ast.Tuple) and source.args:
            self.learn_loop(target.elts[-1], source.args[0])
        elif calls_builtin(source, "zip") and isinstance(target, ast.Tuple):
            for part, given in zip(target.elts, source.args, strict=False):
                self.learn_loop(part, given)
        elif (name := last_name(target)) is not None and (self.gives_element(source) or self.gives_list(source)):
            self.table(target).elements.add(name)

    def held(self, e: ast.expr, kind: str) -> bool:
        if isinstance(e, ast.Name):
            return e.id in vars(self.names)[kind]
        return isinstance(e, ast.Attribute) and e.attr in vars(self.attributes)[kind] and e.attr not in FIELDS

    def gives_element(self, e: ast.expr) -> bool:
        if takes_slice(e):
            return False
        if isinstance(e, ast.Subscript):
            return self.gives_element(e.value) or self.gives_list(e.value)
        if not isinstance(e, ast.Call):
            return self.held(e, "elements")
        if self.member(e.func) in MAKERS or last_name(e.func) in self.results.elements:
            return True
        if last_name(e.func) == "deepcopy" and e.args:
            return self.gives_element(e.args[0])
        reads = isinstance(e.func, ast.Attribute) and e.func.attr in ("getroot", "find", "makeelement")
        return reads and isinstance(e.func, ast.Attribute) and self.gives_element(e.func.value)

    def gives_list(self, e: ast.expr) -> bool:
        if takes_slice(e):
            return self.gives_element(e.value) or self.gives_list(e.value)
        if isinstance(e, ast.ListComp):
            return self.gives_element(e.elt)
        if not isinstance(e, ast.Call):
            return self.held(e, "lists")
        if any(calls_builtin(e, name) for name in LISTED) and e.args:
            return self.gives_element(e.args[0]) or self.gives_list(e.args[0])
        return self.walks(e) or last_name(e.func) in self.results.lists

    def gives_stream(self, e: ast.expr) -> bool:
        if isinstance(e, ast.Call):
            return last_name(e.func) in OPENERS
        if isinstance(e, ast.Attribute) and e.attr in STANDARD:
            return True
        return self.held(e, "streams")

    def walks(self, e: ast.expr) -> bool:
        if not isinstance(e, ast.Call) or not isinstance(e.func, ast.Attribute) or e.func.attr not in WALKS:
            return False
        owner, name = e.func.value, e.func.attr
        if self.gives_element(owner):
            return True
        if name in self.methods or last_name(owner) in self.modules:
            return False
        return name != "findall" or not self.patterns

    def listed(self, e: ast.expr) -> ast.expr | None:
        given = sole_arg(e) if calls_builtin(e, "list") or calls_builtin(e, "tuple") else None
        return given if given is not None and (self.walks(given) or self.gives_element(given)) else None
