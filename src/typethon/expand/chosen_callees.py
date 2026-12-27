import ast
from collections.abc import Iterator
from dataclasses import dataclass
from itertools import count

from typethon.middle.exceptions import EXCEPTIONS
from typethon.syntax.astutil import placed, relocated
from typethon.syntax.declarations import defines
from typethon.syntax.expressions import access_path, named
from typethon.syntax.imports import imports_in
from typethon.syntax.new_nodes import loaded, store_name
from typethon.syntax.scopes import bound_names, bound_within, global_names
from typethon.syntax.walk import Transformer, copied, own_nodes, walk
from typethon.validate.builtin_names import BUILTINS
from typethon.validate.generator_types import yields

BLOCKS = ("body", "orelse", "finalbody")
Written = ast.FunctionDef | ast.AsyncFunctionDef


@dataclass(frozen=True)
class Known:
    callees: set[str]
    imported: set[str]

    def without(self, names: set[str]) -> "Known":
        return Known(self.callees - names, self.imported - names)

    def holds(self, e: ast.expr) -> bool:
        root, *members = access_path(e)
        if not members:
            return named(root, self.callees)
        return named(root, self.imported) and all(isinstance(part, ast.Attribute) for part in members)


class ChosenCalls(Transformer):
    def __init__(self, name: str, picked: str, callees: list[ast.expr]) -> None:
        self.name = name
        self.picked = picked
        self.callees = callees

    def visit_Call(self, node: ast.Call) -> ast.expr:
        self.generic_visit(node)
        if not named(node.func, (self.name,)):
            return node
        *others, made = [self.called(node, callee) for callee in self.callees]
        for number, call in reversed(list(enumerate(others))):
            picked = ast.Compare(loaded(self.picked, node), [ast.Eq()], [placed(ast.Constant(number), node)])
            made = placed(ast.IfExp(placed(picked, node), call, made), node)
        return made

    def visit_Raise(self, node: ast.Raise) -> ast.stmt:
        chosen = isinstance(node.exc, ast.Call) and named(node.exc.func, (self.name,))
        self.generic_visit(node)
        return raised(node, node.exc) if chosen and node.exc is not None else node

    def called(self, node: ast.Call, callee: ast.expr) -> ast.expr:
        func = relocated(copied(callee), node.func)
        return placed(ast.Call(func, copied(node.args), copied(node.keywords)), node)


def raised(node: ast.Raise, exc: ast.expr) -> ast.stmt:
    if not isinstance(exc, ast.IfExp):
        return placed(ast.Raise(exc, copied(node.cause)), node)
    return placed(ast.If(exc.test, [raised(node, exc.body)], [raised(node, exc.orelse)]), node)


def callees_of(chosen: ast.expr) -> list[ast.expr]:
    return [*callees_of(chosen.body), *callees_of(chosen.orelse)] if isinstance(chosen, ast.IfExp) else [chosen]


def numbered(chosen: ast.expr, first: int = 0) -> ast.expr:
    if not isinstance(chosen, ast.IfExp):
        return placed(ast.Constant(first), chosen)
    after = first + len(callees_of(chosen.body))
    return placed(ast.IfExp(chosen.test, numbered(chosen.body, first), numbered(chosen.orelse, after)), chosen)


def blocks_of(func: Written) -> list[list[ast.stmt]]:
    held = [getattr(node, part, None) for node in [func, *own_nodes(func)] for part in BLOCKS]
    return [block for block in held if isinstance(block, list)]


def only_called(name: str, func: Written, after: list[ast.stmt]) -> bool:
    uses = sum(named(node, (name,)) for node in walk(func))
    parts = [node for s in after if not defines(s) for node in own_nodes(s)]
    awaited = {node.value for node in parts if isinstance(node, ast.Await)}
    calls = [node for node in parts if isinstance(node, ast.Call) and named(node.func, (name,))]
    return bool(calls) and uses == len(calls) + 1 and awaited.isdisjoint(calls)


def write_choice(func: Written, block: list[ast.stmt], at: int, known: Known, numbers: Iterator[int]) -> None:
    stmt = block[at]
    if not isinstance(stmt, ast.Assign) or len(stmt.targets) != 1 or not isinstance(stmt.value, ast.IfExp):
        return
    target, after, callees = stmt.targets[0], block[at + 1 :], callees_of(stmt.value)
    if isinstance(target, ast.Name) and all(map(known.holds, callees)) and only_called(target.id, func, after):
        picked = f"$pick{next(numbers)}"
        writer = ChosenCalls(target.id, picked, callees)
        block[at] = placed(ast.Assign([store_name(picked, target)], numbered(stmt.value)), stmt)
        block[at + 1 :] = [writer.visit(s) for s in after]


def write_choices(func: Written, known: Known, numbers: Iterator[int]) -> None:
    shared = global_names(walk(func))
    known = known.without(set[str]().union(*bound_within(func).values()))
    for block in blocks_of(func):
        for at, stmt in enumerate(block):
            if isinstance(stmt, ast.Assign) and not named(stmt.targets[0], shared):
                write_choice(func, block, at, known, numbers)


def known_callees(tree: ast.Module) -> Known:
    functions = {node.name for node in tree.body if isinstance(node, ast.FunctionDef) and not yields(node)}
    classes = {node.name for node in tree.body if isinstance(node, ast.ClassDef)}
    imported = {i.local for i in imports_in(tree)}
    changed = global_names(walk(tree)).union(*(bound_names(node) for node in tree.body if not defines(node)))
    return Known(BUILTINS | EXCEPTIONS.keys() | functions | classes | imported, imported).without(changed)


def write_chosen_calls(tree: ast.Module) -> None:
    known, numbers = known_callees(tree), count()
    for node in tree.body:
        for func in node.body if isinstance(node, ast.ClassDef) else [node]:
            if isinstance(func, Written):
                write_choices(func, known, numbers)
