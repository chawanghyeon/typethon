import ast

from typethon.diagnostics.errors import Diagnostics
from typethon.middle.encoding_names import names_utf8
from typethon.middle.version import PYTHON
from typethon.syntax.astutil import anchor_of, placed, write_as
from typethon.syntax.calls import keyword_values
from typethon.syntax.expressions import is_constant, is_none, leaves, named, string_literal
from typethon.syntax.import_forms import imports_module, module_named
from typethon.syntax.imports import imports_in, imports_whole
from typethon.syntax.names import plain_names
from typethon.syntax.new_nodes import (
    assigning,
    called,
    called_method,
    constants_at,
    loaded,
    module_import,
    name_import,
    part_of,
    store_name,
)
from typethon.syntax.statements import after_imports
from typethon.syntax.walk import Transformer, walk

MODULE, OPENERS = "pathlib", "urllib.request"
OPEN, WALK = "open", "walk"
OPEN_OPTIONS = {"mode", "buffering", "encoding", "errors", "newline"}
MADE, PURE = "Path", "PurePath"
SAME = {"PosixPath": MADE, "PurePosixPath": PURE}
ENCODING, ENCODED = "encoding", {"read_text": 0, "write_text": 1}
WALKED = "_walked_Path"
TOP, LINKS, ITEM = "path_walk_root", "path_walk_links", "path_walk_item"
SHOWN = {WALKED: MADE, TOP: WALK, LINKS: WALK, ITEM: WALK}
OPTIONS = {"top_down": "topdown", "on_error": "onerror", "follow_symlinks": "followlinks"}
HANDLED = "leave it out, as a folder that cannot be read is then skipped, or call `iterdir` in a `try`"
Comprehension = ast.ListComp | ast.SetComp | ast.DictComp | ast.GeneratorExp


def defines_function(tree: ast.Module, name: str) -> bool:
    return any(isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef) and n.name == name for n in walk(tree))


def leave_out_utf8(node: ast.Call, at: int) -> None:
    node.keywords = [k for k in node.keywords if k.arg != ENCODING or not names_utf8(k.value)]
    if len(node.args) == at + 1 and names_utf8(node.args[at]):
        node.args.pop()


class OpenedPaths(Transformer):
    def __init__(self, modules: set[str], openers: bool, encoded: dict[str, int]) -> None:
        self.modules = modules
        self.openers = openers
        self.encoded = encoded

    def visit_Call(self, node: ast.Call) -> ast.Call:
        self.generic_visit(node)
        f = node.func
        if isinstance(f, ast.Attribute) and f.attr in self.encoded:
            leave_out_utf8(node, self.encoded[f.attr])
        if not isinstance(f, ast.Attribute) or f.attr != OPEN or named(f.value, self.modules):
            return node
        requested = self.openers and bool(node.args) and string_literal(leaves(node.args[0])[0]) is None
        if requested or not OPEN_OPTIONS.issuperset(keyword_values(node)):
            return node
        made = called(OPEN, [f.value, *node.args], node)
        made.keywords = node.keywords
        write_as(made, node)
        return made


class WalkedPaths(Transformer):
    def __init__(self, modules: set[str], errors: Diagnostics) -> None:
        self.modules = modules
        self.errors = errors
        self.count = 0

    def walk_over(self, node: ast.For | ast.comprehension) -> ast.Call | None:
        call, target = node.iter, node.target
        func = call.func if isinstance(call, ast.Call) else None
        if not isinstance(call, ast.Call) or not isinstance(func, ast.Attribute) or func.attr != WALK:
            return None
        if named(func.value, self.modules):
            return None
        parts = target.elts if isinstance(target, ast.Tuple) else []
        return call if len(parts) == len(plain_names(parts)) == 3 else None

    def fresh(self, at: ast.AST, *names: str) -> ast.Tuple:
        self.count += 1
        return placed(ast.Tuple([store_name(f"${name}{self.count}", at) for name in names], ast.Store()), at)

    def written_out(self, name: str, value: ast.expr) -> None:
        if not is_constant(value, True) and not is_constant(value, False):
            message = f"`{name}` of `walk` is written out as `True` or `False`"
            self.errors.unsupported(value, message, "write one loop for each of the two")

    def through_os(self, call: ast.Call) -> tuple[ast.Call, bool]:
        assert isinstance(call.func, ast.Attribute)
        given = {**dict(zip(OPTIONS, call.args, strict=False)), **keyword_values(call)}
        handler = given.pop("on_error", None)
        if handler is not None and not is_none(handler):
            self.errors.unsupported(handler, "`on_error` of `walk` is not supported", HANDLED)
        for name, value in given.items():
            self.written_out(name, value)
        top = called_method(call.func.value, TOP, [], call)
        made = placed(ast.Call(part_of(module_named("os", call), WALK, call), [top], []), call)
        made.keywords = [placed(ast.keyword(OPTIONS.get(name, name), value), value) for name, value in given.items()]
        return made, "follow_symlinks" in given and is_constant(given["follow_symlinks"], True)

    def visit_For(self, node: ast.For) -> ast.For:
        self.generic_visit(node)
        call = self.walk_over(node)
        if call is None:
            return node
        at = node.target
        assert isinstance(at, ast.Tuple)
        root, dirs, files = plain_names(at.elts)
        base = self.fresh(at, "root").elts[0]
        assert isinstance(base, ast.Name)
        node.iter, followed = self.through_os(call)
        at.elts[0] = base
        starts: list[ast.stmt] = []
        if not followed and dirs != files:
            folder = called(WALKED, [loaded(base.id, at)], at)
            moved = called_method(folder, LINKS, [loaded(dirs, at), loaded(files, at)], at)
            starts.append(placed(ast.Expr(moved), at))
        if root not in (dirs, files):
            starts.append(assigning(root, called(WALKED, [loaded(base.id, at)], at), at))
        node.body = [*starts, *node.body]
        return node

    def comprehended(self, node: Comprehension) -> Comprehension:
        self.generic_visit(node)
        node.generators = [made for g in node.generators for made in self.steps(g)]
        return node

    visit_ListComp = visit_SetComp = visit_DictComp = visit_GeneratorExp = comprehended

    def steps(self, node: ast.comprehension) -> list[ast.comprehension]:
        call = self.walk_over(node)
        if call is None:
            return [node]
        target = self.fresh(node.target, "root", "dirs", "files")
        source, followed = self.through_os(call)
        root, *others = [loaded(name, target) for name in plain_names(target.elts)]
        parts = [*others, *constants_at([followed], target)]
        item = called_method(called(WALKED, [root], target), ITEM, parts, target)
        found = placed(ast.List([item], ast.Load()), target)
        return [ast.comprehension(target, source, [], 0), ast.comprehension(node.target, found, node.ifs, 0)]


def walk_paths(tree: ast.Module, modules: set[str], errors: Diagnostics) -> None:
    walked = WalkedPaths(modules, errors)
    walked.visit(tree)
    if not walked.count:
        return
    errors.shown |= SHOWN
    at = anchor_of(tree.body)
    named_path = name_import(MODULE, MADE, at)
    named_path.names[0].asname = WALKED
    added: list[ast.stmt] = [named_path] if imports_whole(tree, "os") else [named_path, module_import("os", at)]
    start = after_imports(tree.body)
    tree.body[start:start] = added


def name_the_system(tree: ast.Module) -> None:
    modules = {i.local for i in imports_in(tree) if i.whole and i.module == MODULE}
    for found in imports_in(tree):
        if not found.whole and found.module == MODULE and found.name in SAME:
            found.alias.asname, found.alias.name = found.path, SAME[found.name]
    for node in walk(tree):
        if isinstance(node, ast.Attribute) and node.attr in SAME and named(node.value, modules):
            node.attr = SAME[node.attr]


def lower_paths(tree: ast.Module, errors: Diagnostics) -> None:
    if not imports_module(tree, MODULE):
        return
    name_the_system(tree)
    modules = {i.local for i in imports_in(tree) if i.whole}
    if not defines_function(tree, OPEN):
        encoded = {name: at for name, at in ENCODED.items() if not defines_function(tree, name)}
        OpenedPaths(modules, imports_module(tree, OPENERS), encoded).visit(tree)
    if PYTHON >= 312 and not defines_function(tree, WALK):
        walk_paths(tree, modules, errors)
