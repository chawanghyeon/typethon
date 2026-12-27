import ast
from collections.abc import Callable, Container, Iterator
from dataclasses import dataclass

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.middle.function_names import ASYNC_SOURCE
from typethon.syntax.astutil import placed, source_text
from typethon.syntax.calls import called_name
from typethon.syntax.names import is_store, stored_attributes
from typethon.syntax.new_nodes import assigning, called, called_method, deleting, loaded
from typethon.syntax.statements import is_block, replaced_in
from typethon.syntax.substitution import own_targets
from typethon.syntax.walk import Transformer, children, walk
from typethon.validate.function_rules import declared_global

Comp = ast.ListComp | ast.SetComp | ast.DictComp
IN_ORDER = (ast.Call, ast.keyword, ast.Attribute, ast.Subscript, ast.BinOp, ast.List, ast.Tuple, ast.Await)
LOOPS = ast.For | ast.AsyncFor | ast.While
SCOPES = ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda | ast.ClassDef
Exits = tuple[type[ast.stmt], ...]


def false(node: ast.AST) -> ast.expr:
    return placed(ast.Constant(False), node)


def is_async_comprehension(e: ast.AST | None) -> bool:
    return isinstance(e, Comp) and any(g.is_async for g in e.generators)


def empty_value(comp: Comp) -> ast.expr:
    if isinstance(comp, ast.ListComp):
        return placed(ast.List([], ast.Load()), comp)
    if isinstance(comp, ast.DictComp):
        return placed(ast.Dict([], []), comp)
    return called("set", [], comp)


def added(comp: Comp, name: str) -> ast.stmt:
    if isinstance(comp, ast.DictComp):
        slot = placed(ast.Subscript(loaded(name, comp), comp.key, ast.Store()), comp)
        return placed(ast.Assign([slot], comp.value), comp)
    adds = "append" if isinstance(comp, ast.ListComp) else "add"
    return placed(ast.Expr(called_method(loaded(name, comp), adds, [comp.elt], comp)), comp)


def comprehension_steps(comp: Comp, name: str) -> ast.stmt:
    inner = added(comp, name)
    for g in reversed(comp.generators):
        for test in reversed(g.ifs):
            inner = placed(ast.If(test, [inner], []), test)
        kind = ast.AsyncFor if g.is_async else ast.For
        inner = placed(kind(g.target, g.iter, [inner], []), comp)
    return inner


class Swapped(Transformer):
    def __init__(self, old: ast.expr, new: ast.expr) -> None:
        self.old, self.new = old, new

    def visit(self, node: ast.AST) -> ast.AST:
        return self.new if node is self.old else self.generic_visit(node)


def swapped(e: ast.expr | None, old: ast.expr, new: ast.expr) -> ast.expr:
    made = None if e is None else Swapped(old, new).visit(e)
    assert isinstance(made, ast.expr)
    return made


def plain(e: ast.AST) -> bool:
    return isinstance(e, ast.Name | ast.Constant) or (isinstance(e, ast.Attribute) and plain(e.value))


def first_evaluated(e: ast.AST, before: list[ast.expr]) -> Comp | None:
    if isinstance(e, Comp) and is_async_comprehension(e):
        return e
    if not isinstance(e, IN_ORDER):
        return None
    for part in children(e):
        if isinstance(part, ast.keyword) or (isinstance(part, ast.expr) and not plain(part)):
            return first_evaluated(part, before)
        if isinstance(part, ast.expr) and not (isinstance(e, ast.Call) and part is e.func):
            before.append(part)
    return None


def leaves(block: list[ast.stmt], ends: Exits) -> bool:
    again = any(isinstance(n, ast.Continue) for s in block for n in walk(s))
    return not again and any(isinstance(s, ends) for s in block)


def exits_in(node: ast.AST, ends: Exits) -> Exits:
    if isinstance(node, LOOPS):
        return tuple(e for e in ends if e is not ast.Break)
    caught = isinstance(node, ast.Try) and not all(leaves(h.body, ends) for h in node.handlers)
    return () if caught else ends


def repeated(node: ast.AST, ends: Exits) -> Iterator[ast.AST]:
    yield node
    if isinstance(node, SCOPES):
        return
    inner = exits_in(node, ends)
    for _, value in ast.iter_fields(node):
        if is_block(value) and leaves(value, inner):
            continue
        for child in value if isinstance(value, list) else [value]:
            if isinstance(child, ast.AST):
                yield from repeated(child, inner)


def keeps_source(body: list[ast.stmt], name: str) -> None:
    for n in repeated(ast.Module(body, []), (ast.Return, ast.Break, ast.Raise)):
        if isinstance(n, ast.Name) and n.id == name and not isinstance(n.ctx, ast.Load):
            message = f"`{name}` is read again on each turn of this `async for`, so it is not assigned inside"
            fix = help_only("assign the new iterator to another name")
            raise error_at(n, Code.INVALID_ASSIGNMENT, message, fix)


@dataclass(frozen=True)
class Rebound:
    names: set[str]
    fields: set[str]
    getters: Container[str]

    def holds(self, n: ast.AST) -> bool:
        if isinstance(n, ast.Attribute):
            return n.attr in self.fields or n.attr in self.getters
        return isinstance(n, ast.Name) and n.id in self.names

    def reads(self, e: ast.expr) -> bool:
        return any(map(self.holds, walk(e)))


def rebound_in(functions: list[ast.FunctionDef], getters: Container[str]) -> Rebound:
    stored = {n.id for f in functions for n in walk(f) if is_store(n) and n.id in declared_global(f)}
    return Rebound(stored, {a.attr for f in functions for a in stored_attributes(f)}, getters)


class AsyncLoops(Transformer):
    def __init__(self, rebound: Rebound, fresh: Callable[[], str]) -> None:
        self.rebound = rebound
        self.fresh = fresh

    def visit_AsyncFor(self, node: ast.AsyncFor) -> list[ast.stmt]:
        self.generic_visit(node)
        if called_name(node.iter) == "range" or isinstance(node.iter, ast.List | ast.Tuple | ast.Set | ast.Dict):
            message = f"`{source_text(node.iter)}` waits for nothing, so `async for` does not take it"
            raise error_at(node.iter, Code.INVALID_LOOP, message, help_only("write a plain `for`"))
        held = node.iter if isinstance(node.iter, ast.Name) else None
        if held is not None:
            keeps_source(node.body, held.id)
        name = held.id if held is not None else f"{ASYNC_SOURCE}{self.fresh()}"
        more = f"$am{self.fresh()}"
        step = placed(ast.Call(loaded("anext", node), [loaded(name, node)], []), node)
        fetched = placed(ast.Assign([node.target], placed(ast.Await(step), node)), node)
        stop = placed(
            ast.ExceptHandler(loaded("StopAsyncIteration", node), None, [assigning(more, false(node), node)]), node
        )
        guarded = placed(ast.Try([fetched], [stop], node.body, []), node)
        loop = placed(ast.While(loaded(more, node), [guarded], node.orelse), node)
        setup = [assigning(more, placed(ast.Constant(True), node), node)]
        if held is not None:
            return [*setup, loop]
        done = deleting(name, node)
        return [assigning(name, node.iter, node), *setup, loop, done]

    def hoisted(self, node: ast.Assign | ast.AnnAssign | ast.Return | ast.Expr) -> ast.stmt | list[ast.stmt]:
        self.generic_visit(node)
        out: list[ast.stmt] = []
        before: list[ast.expr] = []
        while node.value is not None and (comp := first_evaluated(node.value, before)) is not None:
            for e in filter(self.rebound.reads, before):
                kept = f"$ab{self.fresh()}"
                out.append(assigning(kept, e, e))
                node.value = swapped(node.value, e, loaded(kept, e))
            before.clear()
            name = f"$ac{self.fresh()}"
            own_targets(comp, self.fresh)
            steps = replaced_in([comprehension_steps(comp, name)], self)
            out += [assigning(name, empty_value(comp), comp), *steps]
            node.value = swapped(node.value, comp, loaded(name, comp))
        return [*out, node] if out else node

    visit_Assign = hoisted
    visit_AnnAssign = hoisted
    visit_Return = hoisted
    visit_Expr = hoisted


def lower_async_loops(func: ast.FunctionDef, rebound: Rebound, fresh: Callable[[], str]) -> None:
    AsyncLoops(rebound, fresh).generic_visit(func)
    for n in walk(func):
        if is_async_comprehension(n):
            raise error_at(
                n,
                Code.UNSUPPORTED_SYNTAX,
                "an async comprehension is the first thing its assignment, `return` or statement evaluates",
                help_only("write an `async for` loop that appends to the collection"),
            )
