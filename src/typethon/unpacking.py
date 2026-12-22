import ast
import copy
from collections.abc import Callable, Container

from typethon.astutil import impure, placed
from typethon.codes import Code
from typethon.errors import error_at
from typethon.program import Taken, Taking, taken_from
from typethon.syntax import loaded, store_name


def simple_root(e: ast.expr, getters: Container[str]) -> ast.Name | None:
    if isinstance(e, ast.Name):
        return e
    field = isinstance(e, ast.Attribute) and e.attr not in getters
    if field or (isinstance(e, ast.Subscript) and not impure(e.slice)):
        assert isinstance(e, ast.Attribute | ast.Subscript)
        return simple_root(e.value, getters)
    return None


def compared(left: ast.expr, op: ast.cmpop, right: ast.expr, node: ast.AST) -> ast.expr:
    return placed(ast.Compare(left, [op], [right]), node)


def assigned(name: str, value: ast.expr, node: ast.AST) -> ast.Assign:
    return placed(ast.Assign([store_name(name, node)], value), node)


def length_of(sequence: ast.expr) -> ast.expr:
    return placed(ast.Call(loaded("len", sequence), [copy.deepcopy(sequence)], []), sequence)


def number(value: int, node: ast.AST) -> ast.expr:
    return placed(ast.Constant(value), node)


def too_few(sequence: ast.expr, needed: int, node: ast.AST) -> ast.stmt:
    said = f"not enough values to unpack (expected at least {needed}, got "
    shown = placed(ast.FormattedValue(length_of(sequence), -1), node)
    message = placed(ast.JoinedStr([placed(ast.Constant(said), node), shown, placed(ast.Constant(")"), node)]), node)
    error = placed(ast.Call(loaded("ValueError", node), [message], []), node)
    short = compared(length_of(sequence), ast.Lt(), number(needed, node), node)
    return placed(ast.If(short, [placed(ast.Raise(error), node)], []), node)


def read_names(e: ast.expr) -> set[str]:
    return {n.id for n in ast.walk(e) if isinstance(n, ast.Name)}


def stored_names(target: ast.Tuple, getters: Container[str]) -> set[str]:
    names: set[str] = set()
    for t in target.elts:
        place = t.value if isinstance(t, ast.Starred) else t
        root = simple_root(place, getters)
        names |= {root.id} if root is not None else read_names(place)
    return names


class StarRewriter(ast.NodeTransformer):
    def __init__(self, fresh: Callable[[], str], taken: dict[str, Taken], getters: set[str]) -> None:
        self.fresh = fresh
        self.getters = getters
        self.taken = taken

    def visit_Assign(self, node: ast.Assign) -> ast.stmt | list[ast.stmt]:
        target = node.targets[0]
        if len(node.targets) != 1 or not isinstance(target, ast.Tuple):
            return node
        stars = [k for k, t in enumerate(target.elts) if isinstance(t, ast.Starred)]
        if not stars:
            return node
        star = target.elts[stars[0]]
        if len(stars) > 1 or not isinstance(star, ast.Starred) or not isinstance(star.value, ast.Name):
            raise error_at(star, Code.UNSUPPORTED_SYNTAX, "a tuple target takes one `*name`")
        return self.unpacked(node, target, stars[0])

    def unpacked(self, node: ast.Assign, target: ast.Tuple, at: int) -> list[ast.stmt]:
        value = node.value
        steps: list[ast.stmt] = []
        if simple_root(value, self.getters) is None or stored_names(target, self.getters) & read_names(value):
            temp = f"$u{self.fresh()}"
            steps.append(assigned(temp, value, node))
            value = loaded(temp, node)
        after = len(target.elts) - at - 1
        if at or after:
            steps.append(too_few(value, at + after, node))
        steps += [self.store(t, self.item(value, k, node)) for k, t in enumerate(target.elts[:at])]
        star = target.elts[at]
        assert isinstance(star, ast.Starred)
        steps.append(self.store(star.value, self.rest(value, at, after, star)))
        for k, t in enumerate(target.elts[at + 1 :], 1):
            steps.append(self.store(t, self.item(value, k - after - 1, node)))
        return steps

    def store(self, target: ast.expr, value: ast.expr) -> ast.stmt:
        return placed(ast.Assign([target], value), target)

    def item(self, sequence: ast.expr, index: int, node: ast.AST) -> ast.expr:
        position = number(index, node)
        if index < 0:
            position = placed(ast.UnaryOp(ast.USub(), number(-index, node)), node)
        return placed(ast.Subscript(copy.deepcopy(sequence), position, ast.Load()), node)

    def rest(self, sequence: ast.expr, at: int, after: int, star: ast.Starred) -> ast.expr:
        index, item = f"$i{self.fresh()}", f"$v{self.fresh()}"
        self.taken[item] = taken_from(star, sequence, Taking.LISTS)
        pair = placed(ast.Tuple([store_name(index, star), store_name(item, star)], ast.Store()), star)
        counted = placed(ast.Call(loaded("enumerate", star), [copy.deepcopy(sequence)], []), star)
        end = placed(ast.BinOp(length_of(sequence), ast.Sub(), number(after, star)), star)
        inside = [
            compared(loaded(index, star), ast.GtE(), number(at, star), star),
            compared(loaded(index, star), ast.Lt(), end, star),
        ]
        return placed(ast.ListComp(loaded(item, star), [ast.comprehension(pair, counted, inside, 0)]), star)
