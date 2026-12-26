import ast
from collections.abc import Sequence

from typethon.diagnostics.errors import Diagnostics
from typethon.libraries.xml.holders import MODULE, PARSERS, WALKS, Definition, Holders
from typethon.middle.library import Expansion, Forms, Rewriting
from typethon.syntax.astutil import placed, source_text, write_as
from typethon.syntax.calls import called_on, calls_builtin, keyword_values, sole_arg
from typethon.syntax.expressions import access_path, is_none, string_literal, takes_slice
from typethon.syntax.imports import imports_in, is_emptied, loads_from
from typethon.syntax.names import attributes_in, is_store
from typethon.syntax.new_nodes import assigning, called_method, loaded, part_of, store_name
from typethon.syntax.statements import replaced_in
from typethon.syntax.walk import Transformer, copied, walk

RENAMED = {("xml.etree", "ElementTree"): MODULE, ("xml.sax", "saxutils"): "xml.sax.saxutils"}
BY_TYPE = {
    "XML": ("XML__bytes",),
    "fromstring": ("fromstring__bytes",),
    "parse": ("parse__text", "parse__bytes"),
    "dump": ("dump__tree",),
    "indent": ("indent__tree",),
}
UNICODE = "unicode"
UNNAMED = "typethon walks the elements below an element that a variable holds, and `{}` is not one"
NAME_FIRST = "write `parent = {}` on the line before, with `assert parent is not None` after a `find`, and use `parent`"
ONE_PARSER = "typethon's ElementTree reads with one parser of its own"
WITHOUT_PARSER = "leave out the parser"


def wants_text(call: ast.Call) -> bool:
    return string_literal_of(argument(call, 1, "encoding")) == UNICODE


def string_literal_of(e: ast.expr | None) -> str | None:
    return None if e is None else string_literal(e)


def argument(call: ast.Call, position: int, name: str) -> ast.expr | None:
    return call.args[position] if len(call.args) > position else keyword_values(call).get(name)


def is_path(e: ast.expr) -> bool:
    return all(isinstance(part, ast.Name | ast.Attribute) for part in access_path(e))


def is_fixed(e: ast.expr) -> bool:
    if isinstance(e, ast.Subscript) and isinstance(e.slice, ast.Constant | ast.Name):
        return is_fixed(e.value)
    root = called_on(e, "getroot")
    return is_path(e) if root is None else is_fixed(root)


def without_argument(call: ast.Call, position: int, name: str) -> tuple[list[ast.expr], list[ast.keyword]]:
    args = [a for i, a in enumerate(call.args) if i != position]
    return args, [k for k in call.keywords if k.arg != name]


class TreeForms(Transformer):
    def __init__(self, holders: Holders, errors: Diagnostics) -> None:
        self.holders = holders
        self.errors = errors
        self.count = 0

    def fresh(self, what: str, stands_for: ast.expr) -> str:
        self.count += 1
        name = f"${what}{self.count}"
        self.errors.shown[name] = source_text(stands_for)
        return name

    def visit_FunctionDef(self, node: Definition) -> ast.AST:
        with self.holders.within(node):
            return self.generic_visit(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> ast.AST:
        return self.visit_FunctionDef(node)

    def bound(self, value: ast.expr, before: list[ast.stmt]) -> ast.expr:
        name = self.fresh("element", value)
        before.append(assigning(name, value, value))
        return loaded(name, value)

    def spots(self, call: ast.Call, owner: ast.expr) -> ast.Call:
        assert isinstance(call.func, ast.Attribute)
        made = placed(ast.Call(part_of(owner, WALKS[call.func.attr], call), call.args, call.keywords), call)
        write_as(made, call)
        return made

    def children_of(self, owner: ast.expr, at: ast.expr) -> ast.Call:
        made = called_method(copied(owner), "$spots_here", [], at)
        write_as(made, at)
        return made

    def at_spot(self, owner: ast.expr, spot: ast.expr, at: ast.expr) -> ast.Call:
        made = called_method(copied(owner), "$at_spot", [spot], at)
        write_as(made, at)
        return made

    def view(self, owner: ast.expr, spots: ast.Call, at: ast.expr) -> ast.expr:
        if not self.reusable(owner):
            return at
        name = self.fresh("spot", at)
        each = ast.comprehension(store_name(name, at), spots, [], 0)
        made = placed(ast.ListComp(self.at_spot(owner, loaded(name, at), at), [each]), at)
        write_as(made, at)
        return made

    def reusable(self, owner: ast.expr) -> bool:
        if is_fixed(owner):
            return True
        text = source_text(owner)
        self.errors.unsupported(owner, UNNAMED.format(text), NAME_FIRST.format(text))
        return False

    def visit_For(self, node: ast.For) -> list[ast.stmt]:
        loop = Loop(self, node)
        node.target, node.iter = loop.spotted(node.target, node.iter)
        node.body = [*loop.first, *node.body]
        self.generic_visit(node)
        return [*replaced_in(loop.before, self), node]

    def visit_comprehension(self, node: ast.comprehension) -> ast.AST:
        source = node.iter
        self.generic_visit(node)
        if node.iter is source and self.holders.gives_element(source) and not is_path(source):
            node.iter = self.view(source, self.children_of(source, source), source)
        return node

    def visit_Call(self, node: ast.Call) -> ast.expr:
        made = self.over_walk(node)
        self.generic_visit(node if made is None else made)
        if made is not None:
            return made
        return self.over_stream(node) or node

    def over_walk(self, node: ast.Call) -> ast.expr | None:
        given = node.args[0] if node.args else None
        listed = self.holders.listed(node)
        if listed is not None:
            return self.view_of(listed, node)
        if self.holders.walks(node):
            return self.view_of(node, node)
        if not isinstance(given, ast.Call) or not self.holders.walks(given):
            return None
        assert isinstance(given.func, ast.Attribute)
        owner = given.func.value
        if calls_builtin(node, "len") and sole_arg(node) is not None:
            write_as(node, copied(node))
            node.args = [self.spots(given, owner)]
            return node
        if calls_builtin(node, "next") and len(node.args) == 2 and is_none(node.args[1]) and self.reusable(owner):
            made = called_method(copied(owner), "$first_of", [self.spots(given, owner)], node)
            write_as(made, node)
            return made
        return None

    def view_of(self, source: ast.expr, at: ast.expr) -> ast.expr:
        if isinstance(source, ast.Call) and isinstance(source.func, ast.Attribute) and self.holders.walks(source):
            return self.view(source.func.value, self.spots(source, source.func.value), at)
        return self.view(source, self.children_of(source, at), at)

    def over_stream(self, node: ast.Call) -> ast.expr | None:
        member = self.holders.member(node.func)
        if member in PARSERS and (len(node.args) > 1 or "parser" in keyword_values(node)):
            self.errors.unsupported(node, ONE_PARSER, WITHOUT_PARSER)
            return None
        if member == "parse":
            source = argument(node, 0, "source")
            if source is None or not self.holders.gives_stream(source):
                return None
            made = called_method(node.func, "$text", [called_method(source, "read", [], source)], node)
            write_as(made, node)
            return made
        owner = called_on(node, "write")
        file = argument(node, 0, "file_or_filename")
        if owner is None or file is None:
            return None
        written = self.holders.gives_element(owner) and self.holders.gives_stream(file)
        return self.written_into(node, owner, file) if written else None

    def written_into(self, node: ast.Call, owner: ast.expr, file: ast.expr) -> ast.expr:
        is_text = (string_literal_of(argument(node, 1, "encoding")) or "").lower() == UNICODE
        args, keywords = without_argument(node, 0, "file_or_filename")
        given = placed(ast.Call(part_of(owner, "$written_bytes", node), args, keywords), node)
        if is_text:
            args, keywords = without_argument(given, 0, "encoding")
            given = placed(ast.Call(part_of(owner, "$written_text", node), args, keywords), node)
        write_as(given, node)
        made = called_method(file, "write", [given], node)
        write_as(made, node)
        return made

    def visit_Subscript(self, node: ast.Subscript) -> ast.expr:
        value = node.value
        sliced = takes_slice(node)
        walked = isinstance(value, ast.Call) and isinstance(value.func, ast.Attribute) and self.holders.walks(value)
        if walked and not sliced and isinstance(value, ast.Call) and isinstance(value.func, ast.Attribute):
            owner = value.func.value
            if self.reusable(owner):
                spot = placed(ast.Subscript(self.spots(value, owner), node.slice, ast.Load()), node)
                made = self.at_spot(owner, spot, node)
                self.generic_visit(made)
                return made
        if sliced and isinstance(node.ctx, ast.Load) and self.holders.gives_element(value):
            write_as(node, copied(node))
            node.value = self.view_of(value, value)
        self.generic_visit(node)
        return node

    def visit_Expr(self, node: ast.Expr) -> ast.stmt | list[ast.stmt]:
        self.generic_visit(node)
        owner = called_on(node.value, "remove")
        taken = sole_arg(node.value) if isinstance(node.value, ast.Call) else None
        if owner is None or taken is None or not self.holders.gives_element(owner):
            return node
        name = self.fresh("number", taken)
        number = assigning(name, part_of(taken, "$number", taken), taken)
        removed = called_method(owner, "$remove_number", [loaded(name, taken)], node.value)
        write_as(removed, node.value)
        return [number, placed(ast.Expr(removed), node)]

    def visit_Assign(self, node: ast.Assign) -> ast.stmt | list[ast.stmt]:
        target = node.targets[0]
        before: list[ast.stmt] = []
        if len(node.targets) == 1 and isinstance(target, ast.Attribute) and self.is_made(target.value):
            if not isinstance(node.value, ast.Constant | ast.Name):
                node.value = self.bound(node.value, before)
            target.value = self.bound(target.value, before)
        self.generic_visit(node)
        return [*replaced_in(before, self), node]

    def is_made(self, e: ast.expr) -> bool:
        if not self.holders.gives_element(e) or is_path(e):
            return False
        return called_on(e, "find") is None or self.reusable(e)


class Loop:
    def __init__(self, forms: TreeForms, node: ast.For) -> None:
        self.forms = forms
        self.holders = forms.holders
        self.stored = {n.id for n in walk(node) if is_store(n)}
        self.before: list[ast.stmt] = []
        self.first: list[ast.stmt] = []

    def spotted(self, target: ast.expr, source: ast.expr) -> tuple[ast.expr, ast.expr]:
        inner = self.holders.listed(source)
        if inner is not None and isinstance(target, ast.Name):
            return self.by_spot(target, inner)
        if self.holders.walks(source) and isinstance(target, ast.Name):
            return self.by_spot(target, source)
        if calls_builtin(source, "reversed") and len(source.args) == 1:
            target, source.args[0] = self.spotted(target, source.args[0])
        elif calls_builtin(source, "enumerate") and isinstance(target, ast.Tuple) and source.args:
            target.elts[-1], source.args[0] = self.spotted(target.elts[-1], source.args[0])
        elif calls_builtin(source, "zip") and isinstance(target, ast.Tuple) and len(target.elts) == len(source.args):
            pairs = [self.spotted(t, s) for t, s in zip(target.elts, source.args, strict=True)]
            target.elts, source.args = [t for t, _ in pairs], [s for _, s in pairs]
        elif self.holders.gives_element(source) and not is_path(source) and self.is_present(source):
            source = self.forms.bound(source, self.before)
        return target, source

    def is_present(self, e: ast.expr) -> bool:
        return called_on(e, "find") is None or self.forms.reusable(e)

    def steady(self, owner: ast.expr) -> ast.expr:
        root = access_path(owner)[0]
        if is_path(owner) and isinstance(root, ast.Name) and root.id not in self.stored:
            return owner
        return self.forms.bound(owner, self.before) if self.is_present(owner) else owner

    def by_spot(self, target: ast.Name, source: ast.expr) -> tuple[ast.expr, ast.expr]:
        if isinstance(source, ast.Call) and isinstance(source.func, ast.Attribute) and self.holders.walks(source):
            owner = self.steady(source.func.value)
            spots = self.forms.spots(source, copied(owner))
        else:
            owner = self.steady(source)
            spots = self.forms.children_of(owner, source)
        name = self.forms.fresh("spot", source)
        found = self.forms.at_spot(owner, loaded(name, target), source)
        self.first.append(placed(ast.Assign([target], found), target))
        return store_name(name, target), spots


class XmlForms(Forms):
    def __init__(self, program: Rewriting, tree: ast.Module) -> None:
        super().__init__(program, tree)
        self.used = attributes_in(tree) | {i.name for i in imports_in(tree) if i.module == MODULE}

    def start(self, tree: ast.Module) -> None:
        for name, others in BY_TYPE.items():
            for other in others if name in self.used else ():
                self.program.internal((MODULE, other), name)
                self.program.definition(placed(ast.Constant(None), tree.body[0]), (MODULE, other))


def lower_elements(tree: ast.Module, given: Expansion) -> None:
    if not any(i.module == MODULE for i in imports_in(tree)):
        return
    TreeForms(Holders(tree), given.errors).visit(tree)
    given.errors.settle(tree)


def module_imports(stmt: ast.ImportFrom) -> Sequence[ast.stmt]:
    made: list[ast.stmt] = []
    for alias in stmt.names:
        module = RENAMED.get((stmt.module or "", alias.name))
        if module is not None:
            made.append(placed(ast.Import([ast.alias(module, alias.asname or alias.name)]), stmt))
            write_as(made[-1], stmt)
    stmt.names = [a for a in stmt.names if (stmt.module or "", a.name) not in RENAMED]
    return made


def name_modules(tree: ast.Module) -> None:
    body: list[ast.stmt] = []
    for stmt in tree.body:
        if loads_from(stmt, ("xml.etree", "xml.sax")):
            body += module_imports(stmt)
        body += [] if is_emptied(stmt) else [stmt]
    tree.body = body
