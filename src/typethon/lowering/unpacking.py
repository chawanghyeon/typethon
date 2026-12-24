import ast
from collections.abc import Callable, Container
from collections.abc import Set as AbstractSet
from dataclasses import dataclass

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.middle.natives import COUNTED
from typethon.middle.program import Taken, Taking, taken_from
from typethon.middle.special import BINARY, COMPARING, REFLECTED, UNARY
from typethon.syntax.astutil import (
    assigned,
    called,
    free_attribute,
    impure,
    indexed,
    loaded,
    placed,
    read_names,
    store_name,
    without_names,
)
from typethon.syntax.comprehensions import stored_pair
from typethon.syntax.scopes import Comprehension
from typethon.syntax.substitution import Replaced
from typethon.syntax.walk import Transformer, copied, walk
from typethon.validate.class_shape import method_decorator, methods_of


def simple_root(e: ast.expr, getters: Container[str]) -> ast.Name | None:
    if isinstance(e, ast.Name):
        return e
    if free_attribute(e, getters) or (isinstance(e, ast.Subscript) and not impure(e.slice)):
        return simple_root(e.value, getters)
    return None


def methods_run(e: ast.AST) -> list[str]:
    if isinstance(e, ast.Subscript):
        return ["__getitem__"]
    if isinstance(e, ast.BinOp):
        return [BINARY[type(e.op)], REFLECTED[type(e.op)]] if type(e.op) in BINARY else []
    if isinstance(e, ast.UnaryOp):
        return [UNARY[type(e.op)]] if type(e.op) in UNARY else []
    return [name for op in e.ops for name in COMPARING.get(type(op), ())] if isinstance(e, ast.Compare) else []


@dataclass(frozen=True)
class Reads:
    getters: Container[str]
    operators: AbstractSet[str]

    def runs(self, e: ast.AST) -> bool:
        if isinstance(e, ast.Attribute):
            return e.attr in self.getters
        return not self.operators.isdisjoint(methods_run(e))

    def settled(self, e: ast.expr) -> bool:
        return not impure(e) and not any(map(self.runs, walk(e)))

    def repeatable(self, e: ast.expr) -> bool:
        return simple_root(e, self.getters) is not None and self.settled(e)


def reads_among(classes: list[ast.ClassDef]) -> Reads:
    getters = {m.name for m in methods_of(classes) if method_decorator(m) == "property"}
    return Reads(getters, {m.name for c in classes for m in methods_of([c]) if m.lineno > c.lineno > 0})


def compared(left: ast.expr, op: ast.cmpop, right: ast.expr, node: ast.AST) -> ast.expr:
    return placed(ast.Compare(left, [op], [right]), node)


def length_of(sequence: ast.expr, at: ast.AST) -> ast.Call:
    return placed(ast.Call(loaded("len", at), [copied(sequence)], []), at)


def number(value: int, node: ast.AST) -> ast.expr:
    return placed(ast.Constant(value), node)


def too_few(sequence: ast.expr, needed: int, node: ast.AST) -> ast.stmt:
    said = f"not enough values to unpack (expected at least {needed}, got "
    shown = placed(ast.FormattedValue(length_of(sequence, sequence), -1), node)
    message = placed(ast.JoinedStr([placed(ast.Constant(said), node), shown, placed(ast.Constant(")"), node)]), node)
    error = placed(ast.Call(loaded("ValueError", node), [message], []), node)
    short = compared(length_of(sequence, sequence), ast.Lt(), number(needed, node), node)
    return placed(ast.If(short, [placed(ast.Raise(error), node)], []), node)


def stored_names(target: ast.Tuple, getters: Container[str]) -> set[str]:
    names: set[str] = set()
    for t in target.elts:
        place = t.value if isinstance(t, ast.Starred) else t
        root = simple_root(place, getters)
        names |= {root.id} if root is not None else read_names(place)
    return names


class ItemRewriter(Transformer):
    def __init__(self, fresh: Callable[[], str], taken: dict[str, Taken], reads: Reads) -> None:
        self.fresh = fresh
        self.reads = reads
        self.taken = taken


class StarRewriter(ItemRewriter):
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
        if stored_names(target, self.reads.getters) & read_names(value) or not self.reads.repeatable(value):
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
        return indexed(sequence, position, node)

    def rest(self, sequence: ast.expr, at: int, after: int, star: ast.Starred) -> ast.expr:
        index, item = f"$i{self.fresh()}", f"$v{self.fresh()}"
        self.taken[item] = taken_from(star, sequence, Taking.REST)
        pair = stored_pair(index, item, star)
        counted = placed(ast.Call(loaded("enumerate", star), [copied(sequence)], []), star)
        end = placed(ast.BinOp(length_of(sequence, sequence), ast.Sub(), number(after, star)), star)
        inside = [
            compared(loaded(index, star), ast.GtE(), number(at, star), star),
            compared(loaded(index, star), ast.Lt(), end, star),
        ]
        return placed(ast.ListComp(loaded(item, star), [ast.comprehension(pair, counted, inside, 0)]), star)


def has_nested(target: ast.Tuple) -> bool:
    return any(isinstance(part, ast.Tuple) for part in target.elts)


class NestedTargets(Transformer):
    def __init__(self, fresh: Callable[[], str]) -> None:
        self.fresh = fresh

    def flat(self, target: ast.Tuple) -> tuple[ast.Tuple, list[tuple[str, ast.Tuple]]]:
        parts: list[ast.expr] = []
        inner: list[tuple[str, ast.Tuple]] = []
        for part in target.elts:
            if isinstance(part, ast.Tuple):
                name = f"$n{self.fresh()}"
                parts.append(store_name(name, part))
                inner.append((name, part))
            else:
                parts.append(part)
        return placed(ast.Tuple(parts, ast.Store()), target), inner

    def steps(self, target: ast.Tuple, value: ast.expr, node: ast.AST) -> list[ast.stmt]:
        flat, inner = self.flat(target)
        out: list[ast.stmt] = [placed(ast.Assign([flat], value), node)]
        for name, part in inner:
            out += self.steps(part, loaded(name, part), node)
        return out

    def visit_Assign(self, node: ast.Assign) -> ast.stmt | list[ast.stmt]:
        target = node.targets[0]
        if len(node.targets) != 1 or not isinstance(target, ast.Tuple) or not has_nested(target):
            return node
        return self.steps(target, node.value, node)

    def visit_For(self, node: ast.For) -> ast.stmt:
        self.generic_visit(node)
        if not isinstance(node.target, ast.Tuple) or not has_nested(node.target):
            return node
        flat, inner = self.flat(node.target)
        unpacked = [step for name, part in inner for step in self.steps(part, loaded(name, part), node)]
        node.target, node.body = flat, [*unpacked, *node.body]
        return node

    def comprehension(self, node: Comprehension) -> ast.expr:
        self.generic_visit(node)
        names: dict[str, ast.expr] = {}
        for g in node.generators:
            g.iter = Replaced(names).visit(g.iter)
            bound = read_names(g.target)
            names = without_names(names, bound)
            if isinstance(g.target, ast.Tuple) and has_nested(g.target):
                g.target, inner = self.flat(g.target)
                for name, part in inner:
                    names |= item_names(part, loaded(name, part))
                    g.ifs = [*part_counts(part, loaded(name, part)), *g.ifs]
            g.ifs = [Replaced(names).visit(c) for c in g.ifs]
        parts = ("key", "value") if isinstance(node, ast.DictComp) else ("elt",)
        for part in parts if names else ():
            setattr(node, part, Replaced(names).visit(getattr(node, part)))
        return node

    visit_ListComp = comprehension
    visit_SetComp = comprehension
    visit_GeneratorExp = comprehension
    visit_DictComp = comprehension


def part_counts(target: ast.Tuple, value: ast.expr) -> list[ast.expr]:
    held = [placed(ast.Subscript(value, number(i, p), ast.Load()), p) for i, p in enumerate(target.elts)]
    inner = [
        c for p, item in zip(target.elts, held, strict=True) if isinstance(p, ast.Tuple) for c in part_counts(p, item)
    ]
    return [called(COUNTED, [value, number(len(target.elts), target)], target), *inner]


def item_names(target: ast.Tuple, value: ast.expr) -> dict[str, ast.expr]:
    names: dict[str, ast.expr] = {}
    for i, part in enumerate(target.elts):
        item = placed(ast.Subscript(value, number(i, part), ast.Load()), part)
        if isinstance(part, ast.Tuple):
            names |= item_names(part, item)
        elif isinstance(part, ast.Name):
            names[part.id] = item
        else:
            message = "a nested target of a comprehension takes names and tuples of names"
            raise error_at(part, Code.UNSUPPORTED_SYNTAX, message, help_only("write a `for` loop"))
    return names
