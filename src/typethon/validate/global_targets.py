import ast
from collections.abc import Mapping

from typethon.diagnostics.errors import Diagnostics
from typethon.syntax.astutil import placed, source_text
from typethon.syntax.expressions import same_expression
from typethon.syntax.names import read_names
from typethon.syntax.new_nodes import annotated_assign, assigning, loaded, store_name
from typethon.syntax.statements import assigned_names, late_value, paired
from typethon.syntax.walk import Transformer, copied

APART = "$global_"
HELD = (ast.Attribute, ast.Subscript, ast.Tuple, ast.List)
MADE = (ast.Constant, ast.Call, ast.Tuple, ast.List, ast.Set, ast.Dict)


def takes_out(target: ast.expr, value: ast.expr | None, stored: set[str]) -> bool:
    pairs = None if value is None else paired(target, value)
    if pairs is None or len(pairs) != 2:
        return False
    place, old = pairs[1][0], pairs[0][1]
    return same_expression(place, old) and stored.isdisjoint(read_names(place))


class GlobalTargets(Transformer):
    def __init__(self, names: frozenset[str], values: Mapping[str, ast.stmt], errors: Diagnostics) -> None:
        self.names = names
        self.values = values
        self.errors = errors
        self.made = 0

    def apart(self, name: str, shown: str) -> str:
        self.made += 1
        made = f"{APART}{name}${self.made}"
        self.errors.shown[made] = shown
        return made

    def global_name(self, name: ast.Name) -> list[ast.Assign]:
        if name.id not in self.names:
            return []
        stored, name.id = name.id, self.apart(name.id, name.id)
        return [assigning(stored, loaded(name.id, name), name)]

    def kept_apart(self, target: ast.expr, value: ast.expr | None, places: bool) -> list[ast.Assign]:
        if isinstance(target, ast.Starred):
            return self.kept_apart(target.value, None, places)
        if isinstance(target, ast.Name):
            return self.global_name(target)
        made: list[ast.Assign] = []
        if not isinstance(target, ast.Tuple | ast.List):
            return made
        for part in list(target.elts):
            stored = {name for s in made for name in assigned_names(s)}
            if stored and places and isinstance(part, HELD) and not takes_out(target, value, stored):
                made.append(self.place(target, value, part))
            made += self.kept_apart(part, None, places)
        return made

    def place(self, target: ast.Tuple | ast.List, value: ast.expr | None, part: ast.expr) -> ast.Assign:
        given, name = late_value(target, value, part), self.apart("", source_text(part))
        target.elts[target.elts.index(part)] = store_name(name, part)
        return placed(ast.Assign([part], given or loaded(name, part)), part)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.stmt:
        return node

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> ast.stmt:
        return node

    def one_by_one(self, node: ast.Assign) -> list[ast.stmt]:
        pairs = paired(node.targets[0], node.value) if len(node.targets) == 1 else None
        given: list[ast.stmt] = []
        stores: list[ast.stmt] = []
        for target, value in pairs or ():
            if not isinstance(target, ast.Name) or target.id not in self.names or not isinstance(value, MADE):
                return []
            written, name = self.values.get(target.id), self.apart(target.id, target.id)
            part = assigning(name, value, target)
            typed = isinstance(written, ast.AnnAssign)
            given.append(annotated_assign(part, copied(written.annotation)) if typed else part)
            stores.append(assigning(target.id, loaded(name, target), target))
        return [*given, *stores]

    def visit_Assign(self, node: ast.Assign) -> ast.stmt | list[ast.stmt]:
        apart = self.one_by_one(node)
        if apart:
            return apart
        parts = [t for t in node.targets if isinstance(t, ast.Tuple | ast.List)]
        value = node.value if len(node.targets) == 1 else None
        return [node, *(s for t in parts for s in self.kept_apart(t, value, True))]

    def visit_For(self, node: ast.For | ast.AsyncFor) -> ast.stmt:
        self.generic_visit(node)
        node.body = [*self.kept_apart(node.target, None, False), *node.body]
        return node

    def visit_AsyncFor(self, node: ast.AsyncFor) -> ast.stmt:
        return self.visit_For(node)

    def visit_With(self, node: ast.With | ast.AsyncWith) -> ast.stmt:
        self.generic_visit(node)
        bound = [item.optional_vars for item in node.items if item.optional_vars is not None]
        node.body = [*(s for target in bound for s in self.kept_apart(target, None, True)), *node.body]
        return node

    def visit_AsyncWith(self, node: ast.AsyncWith) -> ast.stmt:
        return self.visit_With(node)
