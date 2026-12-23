import ast

from typethon.diagnostics.errors import Diagnostics, inside_library
from typethon.middle.program import DictView, ForLoop, Func, Keyed, public
from typethon.middle.types import ClassT, Type
from typethon.syntax.astutil import is_place, method_call, named, part_of, yielded
from typethon.typeck.context import CheckContext

CONTAINED = {"deque": "items", "Counter": "counts", "OrderedDict": "data", "defaultdict": "data"}


def iterated_field(node: ast.FunctionDef) -> str | None:
    loop = node.body[0] if len(node.body) == 1 else None
    if not isinstance(loop, ast.For) or loop.orelse or not isinstance(loop.target, ast.Name) or len(loop.body) != 1:
        return None
    given, held = yielded(loop.body[0]), loop.iter
    same = given is not None and named(given, (loop.target.id,))
    return held.attr if same and isinstance(held, ast.Attribute) and named(held.value, ("self",)) else None


def delegates(func: Func) -> bool:
    return func.name.endswith(".__iter__") and iterated_field(func.node) is not None


class LibraryObjects(CheckContext):
    errors: Diagnostics
    key_loops: list[tuple[str, str]]
    tried: set[str]
    trying: bool
    for_loops: dict[ast.For, ForLoop]
    keyed: dict[ast.Call, Keyed]

    def start_library(self) -> None:
        self.key_loops, self.tried, self.trying = [], set(), False

    def library_specials(self) -> None:
        for func in [] if self.trying else self.special_methods():
            if self.from_library(func) and func.name not in self.tried:
                self.tried.add(func.name)
                if not delegates(func):
                    self.trial(func)

    def can_lend(self, name: str, node: ast.AST) -> bool:
        exports = self.module.exports
        unlisted = exports is not None and "." not in name and name not in exports
        return self.module.executable or inside_library(node) or not public(name) or unlisted

    def from_library(self, func: Func) -> bool:
        return self.made_by_library(func.owner or "")

    def library_type(self, t: Type | None) -> bool:
        return isinstance(t, ClassT) and self.made_by_library(t.name)

    def made_by_library(self, name: str) -> bool:
        made = self.instances.get(name)
        return made is not None and made.template in self.errors.shown

    def library_template(self, func: Func) -> bool:
        return bool(func.patterns) and func.template is None and func.name in self.errors.shown

    def held_by_library(self, e: ast.expr) -> ast.expr:
        t = self.variable_place(e) if is_place(e) else None
        made = self.instances.get(t.name) if isinstance(t, ClassT) else None
        name = None if made is None else CONTAINED.get(self.errors.shown.get(made.template, ""))
        return e if name is None else part_of(e, name, e)

    def held_items(self, e: ast.expr) -> ast.expr:
        held = self.held_by_library(e)
        t = self.types.get(e)
        func = self.funcs.get(f"{t.name}.__iter__") if held is e and is_place(e) and isinstance(t, ClassT) else None
        name = None if func is None else iterated_field(func.node)
        return held if name is None else part_of(e, name, e)

    def looping_keys(self, s: ast.For) -> tuple[str, str] | None:
        loop = self.for_loops[s]
        target = s.target.elts[0] if isinstance(s.target, ast.Tuple) else s.target
        source, viewed = loop.source, method_call(loop.source)
        keyed = loop.view is DictView.KEYS if viewed is None else viewed[1].attr == "items"
        source = source if viewed is None else viewed[1].value
        path = self.path_key(source) if keyed and is_place(source) else None
        return None if path is None or not isinstance(target, ast.Name) else (self.bindings.key(target), path)

    def keyed_by_loop(self, e: ast.Subscript) -> ast.expr:
        if e.slice in self.keyed:
            return self.held_by_library(e.value)
        if not self.key_loops or not isinstance(e.slice, ast.Name) or not isinstance(e.ctx, ast.Load):
            return e.value
        held = self.held_by_library(e.value)
        return held if (self.bindings.key(e.slice), self.path_key(held)) in self.key_loops else e.value
