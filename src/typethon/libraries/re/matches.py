import ast
from collections.abc import Callable
from dataclasses import replace

from typethon.diagnostics.errors import Diagnostics
from typethon.libraries.re.flow import MatchFlow, in_turn, loose_names
from typethon.libraries.re.groups import Groups
from typethon.libraries.re.patterns import Patterns, Registry, written_text
from typethon.syntax.astutil import placed, write_as
from typethon.syntax.calls import call_args, method_call, starred
from typethon.syntax.expressions import is_none, named, visited
from typethon.syntax.names import plain_names
from typethon.syntax.new_nodes import called, called_method, tuple_of
from typethon.syntax.statements import assigned_target
from typethon.syntax.walk import Transformer, copied, walk

READS = ("group", "groups", "groupdict")


def spread_tuples(args: list[ast.expr]) -> list[ast.expr]:
    found: list[ast.expr] = []
    for a in args:
        if isinstance(a, ast.Starred) and isinstance(a.value, ast.Tuple):
            found += a.value.elts
        else:
            found.append(a)
    return found


def items_in_turn(tree: ast.Module) -> set[ast.AST]:
    nodes = list(walk(tree))
    found = set[ast.AST](e for n in nodes for e in in_turn(n))
    names = set(plain_names(found))
    return found | {n.value for n in nodes if isinstance(n, ast.Assign) and named(n.targets[0], names)}


def rows_in_turn(tree: ast.Module, turns: set[ast.AST]) -> set[ast.AST]:
    names = set(plain_names(turns))
    loops = [n for n in walk(tree) if isinstance(n, ast.For | ast.comprehension)]
    return set[ast.AST](n.iter for n in loops if named(n.target, names))


def typed_by_use(tree: ast.Module) -> set[ast.AST]:
    nodes = list(walk(tree))
    held = set[ast.AST](n.value for n in nodes if isinstance(n, ast.Subscript | ast.Attribute))
    return held | {n.value for n in nodes if isinstance(n, ast.keyword) and n.arg is None}


class MatchCalls(Patterns, Transformer):
    def __init__(self, tree: ast.Module, errors: Diagnostics, registry: Registry) -> None:
        super().__init__(tree, errors, registry)
        self.shapes = MatchFlow(tree, registry).run()
        self.turns = items_in_turn(tree)
        self.used = typed_by_use(tree)
        self.loose = loose_names(tree, attributes=True)

    def expression(self, e: ast.expr) -> ast.expr:
        return visited(self, e)

    def number(self, value: int, at: ast.AST) -> ast.expr:
        return placed(ast.Constant(value), at)

    def groups_known(self, e: ast.expr) -> Groups | None:
        shape = self.shapes.get(e)
        if shape is None:
            return None
        groups = self.registry.groups(shape.pids)
        return replace(groups, certain=groups.certain | shape.taken)

    def match_call(self, node: ast.Call, func: ast.Attribute) -> ast.expr | None:
        groups = self.groups_known(func.value) if func.attr in READS else None
        if groups is None or starred(node.args):
            return None
        read: Callable[[ast.Call, ast.expr, Groups], ast.expr | None] = getattr(self, f"read_{func.attr}")
        return read(node, func.value, groups)

    def reading(self, match: ast.expr, method: str, args: list[ast.expr], node: ast.expr) -> ast.expr:
        receiver = copied(match) if isinstance(match, ast.Name) else self.expression(match)
        made = called_method(receiver, method, args, node)
        write_as(made, node)
        return made

    def group_item(self, match: ast.expr, key: ast.expr, groups: Groups, node: ast.expr) -> ast.expr:
        text = self.text_of(key)
        place = groups.place(text, key)
        if place is None:
            return self.reading(match, "group" if text is None else "$group_named", [self.expression(key)], node)
        if place == 0:
            return self.reading(match, "$whole", [], node)
        return self.reading(match, "$taken" if place in groups.certain else "group", [self.number(place, key)], node)

    def read_group(self, node: ast.Call, match: ast.expr, groups: Groups) -> ast.expr | None:
        if node.keywords or (len(node.args) > 1 and not isinstance(match, ast.Name)):
            return None
        items = [self.group_item(match, key, groups, node) for key in node.args or [self.number(0, node)]]
        return items[0] if len(items) == 1 else self.row(items, node)

    def row(self, items: list[ast.expr], node: ast.expr) -> ast.expr:
        made = tuple_of(items, node)
        write_as(made, node)
        return made

    def read_groups(self, node: ast.Call, match: ast.expr, groups: Groups) -> ast.expr | None:
        given = call_args(node)
        if not groups.count or len(given) > 1:
            return None
        if node not in self.turns and isinstance(match, ast.Name):
            return self.group_row(node, match, groups)
        return self.reading(match, "$all_groups", [], node) if groups.all_certain and not given else None

    def group_row(self, node: ast.Call, match: ast.Name, groups: Groups) -> ast.expr | None:
        default = next((d for d in call_args(node) if not is_none(d)), None)
        if groups.count is None or (default is not None and written_text(default) is None):
            return None
        items: list[ast.expr] = []
        for k in range(1, groups.count + 1):
            place = self.number(k, node)
            if k in groups.certain:
                items.append(self.reading(match, "$taken", [place], node))
            elif default is None:
                items.append(self.reading(match, "group", [place], node))
            else:
                items.append(self.reading(match, "$group_or", [place, copied(default)], node))
        return self.row(items, node)

    def read_groupdict(self, node: ast.Call, match: ast.expr, groups: Groups) -> ast.expr | None:
        if call_args(node) or node not in self.used or not groups.named:
            return None
        return self.reading(match, "$all_named", [], node)

    def visit_Assign(self, node: ast.Assign) -> ast.AST:
        target = assigned_target(node)
        if isinstance(target, ast.Tuple):
            self.unfold_map(node)
        if isinstance(target, ast.Name) and target.id in self.frames[-1].single and target.id not in self.loose:
            self.used.add(node.value)
        self.generic_visit(node)
        return node

    def unfold_map(self, node: ast.Assign | ast.Starred) -> None:
        node.value = self.mapped_row(node.value) or node.value

    def mapped_row(self, value: ast.expr) -> ast.expr | None:
        mapping = isinstance(value, ast.Call) and named(value.func, ("map",)) and self.binding("map") is None
        if not isinstance(value, ast.Call) or not mapping or value.keywords or len(value.args) != 2:
            return None
        function, source = value.args
        read = method_call(source)
        if not isinstance(function, ast.Name) or read is None or read[1].attr != "groups":
            return None
        match = read[1].value
        groups = self.groups_known(match)
        if groups is None or not isinstance(match, ast.Name) or len(call_args(read[0])) > 1:
            return None
        found = self.group_row(read[0], match, groups)
        if not isinstance(found, ast.Tuple):
            return None
        return self.row([called(function.id, [item], value) for item in found.elts], value)
