import ast
from collections.abc import Callable, Container, Iterable
from typing import TypeGuard

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, error_at, help_only
from typethon.lowering.builtin_lowering import KEYS
from typethon.lowering.unpacking import ItemRewriter, JoinedLoops, Reads
from typethon.middle.format_spec import written_repr
from typethon.middle.program import Taken, Taking, taken_from
from typethon.middle.special import DELEGATES
from typethon.syntax.astutil import placed, source_text, write_as
from typethon.syntax.calls import called_name, calls_builtin, is_method, starred
from typethon.syntax.comprehensions import each_of, items_written
from typethon.syntax.expressions import access_path, named, same_expression
from typethon.syntax.names import read_names
from typethon.syntax.new_nodes import (
    as_list,
    assigning,
    called,
    called_method,
    entries_given,
    loaded,
    store_name,
    whole,
    yielding_item,
)
from typethon.syntax.scopes import assignments_of
from typethon.syntax.statements import caught_classes
from typethon.syntax.substitution import own_targets
from typethon.syntax.walk import Transformer, copied, nodes_in, walk

LOOP_ONLY = ("range", "enumerate", "zip", "reversed")
READ_AT_START = ("range", "reversed")
DICT_VIEWS = ("items", "keys", "values")
CONSUMERS = ("sorted", "set", "frozenset", "sum", "min", "max", "any", "all")
STOPPING = ("any", "all")
KEY_CONSUMERS = (*CONSUMERS, "list", "tuple", "len", "enumerate", "zip", "iter", "reversed", "map", "filter", KEYS)
KEY_METHODS = ("join",)
SHARED_DISPLAYS = (ast.List, ast.Dict, ast.Set, ast.ListComp, ast.DictComp, ast.SetComp)
FRESH_PARTS = (*SHARED_DISPLAYS, ast.BinOp, ast.Slice)


def consumed(node: ast.Call) -> Taking:
    if not any(kw.arg == "key" for kw in node.keywords):
        return Taking.READS
    return Taking.LISTS if named(node.func, ("sorted",)) else Taking.HANDS_OUT


def is_fromkeys(e: ast.expr) -> TypeGuard[ast.Call]:
    return (
        isinstance(e, ast.Call)
        and isinstance(e.func, ast.Attribute)
        and e.func.attr == "fromkeys"
        and named(e.func.value, ("dict",))
        and not e.keywords
    )


def replaces(place: ast.AST, read: ast.expr) -> bool:
    if isinstance(place, ast.Subscript) and isinstance(read, ast.Subscript):
        return same_expression(place.value, read.value)
    return same_expression(place, read)


def places_stored(function: ast.expr, block: list[ast.AST]) -> list[ast.AST]:
    held = access_path(function)[1:]
    places = [n for n in nodes_in(block) if isinstance(n, ast.Attribute | ast.Subscript)]
    return [n for n in places if not isinstance(n.ctx, ast.Load) and any(replaces(n, part) for part in held)]


def stays_same(function: ast.expr, node: ast.For) -> None:
    block: list[ast.AST] = [node.target, *node.body]
    named_again = [(n, name) for name in sorted(read_names(function)) for n in assignments_of(block, name)]
    stored = [*named_again, *((n, source_text(n)) for n in places_stored(function, block))]
    if stored:
        at, what = stored[0]
        raise error_at(
            at,
            Code.INVALID_ASSIGNMENT,
            f"`{what}` is read again for each item of this loop, so it is not assigned inside",
            help_only(f"assign the new value {'to another name' if named_again else 'after the loop'}"),
        )


def one_for_all(value: ast.AST) -> CompileError:
    return error_at(
        value,
        Code.SHARED_REFERENCE,
        "`dict.fromkeys` stores the same object under every key in CPython",
        help_only("write the comprehension `{k: ... for k in xs}`, which builds one for each key"),
    )


def fromkeys_value(node: ast.Call) -> ast.expr:
    if len(node.args) == 1:
        raise error_at(
            node,
            Code.UNSUPPORTED_SYNTAX,
            "`dict.fromkeys(xs)` makes a dict whose values are all None, and a dict holds no None values",
            help_only("write `list(dict.fromkeys(xs))` to drop duplicates, or `{k: True for k in xs}`"),
        )
    if len(node.args) != 2:
        raise error_at(node, Code.INVALID_ARGUMENTS, f"`fromkeys` takes 1 or 2 arguments, got {len(node.args)}")
    value = node.args[1]
    if isinstance(value, SHARED_DISPLAYS):
        raise one_for_all(value)
    return value


def loop_only(e: ast.expr) -> bool:
    if not isinstance(e, ast.Call):
        return False
    if isinstance(e.func, ast.Attribute):
        return e.func.attr in DICT_VIEWS and not e.args
    return named(e.func, LOOP_ONLY)


def width(e: ast.expr) -> int:
    if not isinstance(e, ast.Call):
        return 1
    if named(e.func, ("zip",)):
        return len(e.args)
    pairs = named(e.func, ("enumerate",)) or is_method(e, "items")
    return 2 if pairs and loop_only(e) else 1


def bound_names(
    source: ast.expr, count: int, fresh: Callable[[], str], taken: dict[str, Taken], by: Taken
) -> tuple[ast.comprehension, list[ast.expr]]:
    names = [f"$v{fresh()}" for _ in range(count)]
    taken.update(dict.fromkeys(names, by))
    stored: list[ast.expr] = [store_name(n, source) for n in names]
    target = stored[0] if count == 1 else placed(ast.Tuple(stored, ast.Store()), source)
    return ast.comprehension(target, source, [], 0), [loaded(n, source) for n in names]


def items_of(source: ast.expr, fresh: Callable[[], str], taken: dict[str, Taken], by: Taken) -> ast.ListComp:
    generator, loads = bound_names(source, width(source), fresh, taken, by)
    loops = JoinedLoops(fresh, taken).generators(generator)
    return placed(ast.ListComp(whole(loads, source), loops), source)


def entries_of(source: ast.expr, fresh: Callable[[], str], taken: dict[str, Taken], by: Taken) -> ast.DictComp:
    if isinstance(source, ast.GeneratorExp) and isinstance(source.elt, ast.Tuple) and len(source.elt.elts) == 2:
        return ast.DictComp(*source.elt.elts, source.generators)
    if isinstance(source, ast.GeneratorExp):
        pair = placed(ast.List([source.elt], ast.Load()), source.elt)
        generator, (key, value) = bound_names(pair, 2, fresh, taken, by)
        return ast.DictComp(key, value, [*source.generators, generator])
    generator, (key, value) = bound_names(source, 2, fresh, taken, by)
    return ast.DictComp(key, value, JoinedLoops(fresh, taken).generators(generator))


def require_unread(receiver: ast.expr, given: ast.expr, late: Iterable[ast.AST] = ()) -> None:
    read = walk(given) if isinstance(given, ast.GeneratorExp) else late
    if any(same_expression(n, receiver) for n in read):
        raise error_at(
            given,
            Code.INVALID_ARGUMENT_TYPE,
            f"this reads `{source_text(receiver)}` while its items are added to `{source_text(receiver)}` one by one",
            help_only("write a `for` loop that adds each item, or a list `[...]` to work all of them out first"),
        )


def text_of(value: ast.expr, node: ast.AST) -> ast.expr:
    return called("str", [value], node)


class IterableRewriter(ItemRewriter):
    def __init__(
        self, fresh: Callable[[], str], taken: dict[str, Taken], yielding: Container[str], reads: Reads
    ) -> None:
        super().__init__(fresh, taken, reads)
        self.yielding = yielding

    def iterated(self, e: ast.expr) -> bool:
        if not isinstance(e, ast.Call):
            return False
        f = e.func
        return loop_only(e) or named(f, self.yielding) or (isinstance(f, ast.Attribute) and f.attr in self.yielding)

    def visit_FormattedValue(self, node: ast.FormattedValue) -> ast.FormattedValue:
        self.generic_visit(node)
        written_repr(node)
        return node

    def visit_For(self, node: ast.For) -> ast.For:
        self.read_keys(node)
        self.generic_visit(node)
        return node

    def visit_comprehension(self, node: ast.comprehension) -> ast.comprehension:
        self.read_keys(node)
        self.generic_visit(node)
        return node

    def read_keys(self, node: ast.For | ast.comprehension) -> None:
        node.iter = self.keys_alone(node.iter)

    def keys_alone(self, e: ast.expr) -> ast.expr:
        alone = is_fromkeys(e) and len(e.args) == 1
        return self.fromkeys(e, placed(ast.Constant(True), e)) if alone and isinstance(e, ast.Call) else e

    def visit_Starred(self, node: ast.Starred) -> ast.AST:
        node.value = self.keys_alone(node.value)
        return self.generic_visit(node)

    def visit_Compare(self, node: ast.Compare) -> ast.AST:
        if isinstance(node.ops[-1], ast.In | ast.NotIn):
            node.comparators[-1] = self.keys_alone(node.comparators[-1])
        return self.generic_visit(node)

    def fromkeys(self, node: ast.Call, value: ast.expr) -> ast.DictComp:
        by = taken_from(node, node.args[0], Taking.READS)
        first, value = self.worked_out(node, value) if self.made_once(value) else ([], value)
        source = items_written(node.args[0])
        generator, (key,) = bound_names(source, 1, self.fresh, self.taken, by)
        loops = JoinedLoops(self.fresh, self.taken).generators(generator)
        return placed(ast.DictComp(key, value, [*first, *loops]), node)

    def made_once(self, value: ast.expr) -> bool:
        return not self.reads.settled(value) or any(isinstance(n, FRESH_PARTS) for n in walk(value))

    def worked_out(self, node: ast.Call, value: ast.expr) -> tuple[list[ast.comprehension], ast.expr]:
        first: list[ast.comprehension] = []
        if not self.reads.settled(value):
            node.args[0] = self.held(node.args[0], node, first)
        loop, (kept,) = self.once(value, taken_from(value, value, Taking.EVERY_KEY))
        return [*first, loop], kept

    def once(self, e: ast.expr, by: Taken) -> tuple[ast.comprehension, list[ast.expr]]:
        return bound_names(placed(ast.List([e], ast.Load()), e), 1, self.fresh, self.taken, by)

    def held(self, e: ast.expr, node: ast.Call, first: list[ast.comprehension]) -> ast.expr:
        if self.unmoved(e):
            return e
        if isinstance(e, ast.GeneratorExp):
            e.generators[0].iter = self.held(e.generators[0].iter, node, first)
            return e
        if isinstance(e, ast.Call) and self.iterated(e):
            if isinstance(e.func, ast.Attribute):
                e.func.value = self.held(e.func.value, node, first)
            e.args = [self.held(a, node, first) for a in e.args]
            for keyword in e.keywords:
                keyword.value = self.held(keyword.value, node, first)
            return e
        loop, (kept,) = self.once(e, taken_from(node, e, Taking.READS))
        first.append(loop)
        return kept

    def unmoved(self, e: ast.expr) -> bool:
        return self.reads.settled(e) and not any(isinstance(n, ast.BinOp | ast.Slice) for n in walk(e))

    def visit_Tuple(self, node: ast.Tuple) -> ast.expr:
        self.generic_visit(node)
        if not isinstance(node.ctx, ast.Load) or not starred(node.elts):
            return node
        items = as_list(node)
        call = called("tuple", [items], node)
        write_as(call, node)
        return call

    def shown(self, arg: ast.expr) -> ast.expr:
        if not isinstance(arg, ast.Starred):
            return text_of(arg, arg)
        if isinstance(arg.value, ast.GeneratorExp):
            made = ast.ListComp(text_of(arg.value.elt, arg), arg.value.generators)
            return placed(ast.Starred(placed(made, arg), ast.Load()), arg)
        name = f"$p{self.fresh()}"
        each = each_of(name, arg.value, arg)
        return placed(ast.Starred(placed(ast.ListComp(text_of(loaded(name, arg), arg), [each]), arg), ast.Load()), arg)

    def joined_after(self, shown: ast.expr, sep: ast.expr) -> ast.expr:
        items, (kept,) = self.once(shown, taken_from(shown, shown, Taking.READS))
        between, (text,) = self.once(sep, taken_from(sep, sep, Taking.READS))
        made = placed(ast.ListComp(called_method(text, "join", [kept], sep), [items, between]), shown)
        return called_method(placed(ast.Constant(""), shown), "join", [made], shown)

    def printed(self, node: ast.Call) -> ast.Call:
        sep = next((kw.value for kw in node.keywords if kw.arg == "sep"), placed(ast.Constant(" "), node))
        shown = placed(ast.List([self.shown(a) for a in node.args], ast.Load()), node)
        joined = called_method(sep, "join", [shown], node) if self.reads.settled(sep) else self.joined_after(shown, sep)
        node.args.clear()
        node.args.append(joined)
        node.keywords = [kw for kw in node.keywords if kw.arg != "sep"]
        return node

    def visit_Call(self, node: ast.Call) -> ast.expr:
        if named(node.func, KEY_CONSUMERS) or (isinstance(node.func, ast.Attribute) and node.func.attr in KEY_METHODS):
            node.args = [self.keys_alone(a) for a in node.args]
        self.generic_visit(node)
        self.first_items(node)
        if is_fromkeys(node):
            return self.fromkeys(node, fromkeys_value(node))
        if named(node.func, ("print",)) and starred(node.args):
            return self.printed(node)
        if named(node.func, ("list", "tuple")) and len(node.args) == 1 and not node.keywords:
            comp = self.listed_items(node)
            if named(node.func, ("tuple",)):
                node.args[0] = comp
                return node
            return comp
        if named(node.func, ("dict",)) and len(node.args) <= 1 and (node.args or node.keywords):
            return self.table(node)
        if isinstance(node.func, ast.Attribute) and len(node.args) == 1:
            node.args[0] = self.handed(node, node.func.attr)
        if named(node.func, CONSUMERS) and node.args and self.iterated(node.args[0]):
            by = taken_from(node, node.args[0], consumed(node))
            items = items_of(node.args[0], self.fresh, self.taken, by)
            stops = named(node.func, STOPPING) and not loop_only(node.args[0])
            node.args[0] = placed(ast.GeneratorExp(items.elt, items.generators), items) if stops else items
        return node

    def first_items(self, node: ast.Call) -> None:
        source = node.args[0] if named(node.func, ("next",)) and node.args else None
        if not isinstance(source, ast.Call) or not named(source.func, ("iter",)) or len(source.args) != 1:
            return
        by = taken_from(source, source.args[0], Taking.HANDS_OUT)
        items = items_of(source.args[0], self.fresh, self.taken, by)
        node.args[0] = placed(ast.GeneratorExp(items.elt, items.generators), source)

    def table(self, node: ast.Call) -> ast.expr:
        whole = [
            placed(entries_of(source, self.fresh, self.taken, taken_from(node, source, Taking.DICTS)), node)
            for source in node.args
        ]
        if not node.keywords:
            return whole[0]
        if len(node.keywords) > 1 and any(kw.arg is None for kw in node.keywords):
            advice = 'write a display, as `{**d, "key": value}`, which keeps the last value of a key given twice'
            raise error_at(node, Code.UNSUPPORTED_SYNTAX, "`dict` takes one `**` or named keywords", help_only(advice))
        return entries_given(whole, node)

    def handed(self, node: ast.Call, method: str) -> ast.expr:
        arg = node.args[0]
        if method == "join" and called_name(arg) == "reversed":
            return items_of(arg, self.fresh, self.taken, taken_from(node, arg, Taking.READS))
        return self.extended(node) if method == "extend" else arg

    def read_late(self, e: ast.expr) -> list[ast.expr]:
        if not isinstance(e, ast.Call) or not self.iterated(e) or named(e.func, READ_AT_START):
            return []
        parts = [*e.args, *(kw.value for kw in e.keywords)]
        return [*parts, *(late for part in parts for late in self.read_late(part))]

    def visit_AugAssign(self, node: ast.AugAssign) -> ast.AugAssign:
        self.generic_visit(node)
        if isinstance(node.op, ast.Add):
            require_unread(node.target, node.value, self.read_late(node.value))
        return node

    def extended(self, node: ast.Call) -> ast.expr:
        arg = node.args[0]
        assert isinstance(node.func, ast.Attribute)
        require_unread(node.func.value, arg, self.read_late(arg))
        if self.iterated(arg):
            return placed(items_of(arg, self.fresh, self.taken, taken_from(node, arg, Taking.HANDS_OUT)), arg)
        return items_written(arg)

    def listed_items(self, node: ast.Call) -> ast.ListComp:
        arg = node.args[0]
        if isinstance(arg, ast.GeneratorExp):
            return placed(ast.ListComp(arg.elt, arg.generators), node)
        return placed(items_of(arg, self.fresh, self.taken, taken_from(node, arg, Taking.LISTS)), node)


class YieldedLoops(Transformer):
    def __init__(self, fresh: Callable[[], str], taken: dict[str, Taken]) -> None:
        self.fresh = fresh
        self.taken = taken

    def visit_Expr(self, node: ast.Expr) -> ast.stmt:
        source = node.value.value if isinstance(node.value, ast.YieldFrom) else None
        if isinstance(source, ast.GeneratorExp):
            return self.nested(source)
        if source is None or width(source) == 1:
            return node
        by = Taken(node.value, f"yield from {source_text(source)}", source_text(source), Taking.HANDS_OUT)
        generator, loads = bound_names(source, width(source), self.fresh, self.taken, by)
        return self.loop(generator, [yielding_item(whole(loads, source), source)])

    def apart(self, source: ast.GeneratorExp) -> ast.GeneratorExp:
        own_targets(source, self.fresh)
        return source

    def nested(self, source: ast.GeneratorExp) -> ast.stmt:
        self.apart(source)
        body: list[ast.stmt] = [yielding_item(source.elt, source)]
        for generator in reversed(source.generators):
            for test in reversed(generator.ifs):
                body = [placed(ast.If(test, body, []), test)]
            body = [self.loop(generator, body)]
        return body[0]

    def loop(self, generator: ast.comprehension, body: list[ast.stmt]) -> ast.stmt:
        return placed(ast.For(generator.target, generator.iter, body, []), generator.iter)


class YieldFromRewriter(Transformer):
    def __init__(self, fresh: Callable[[], str], taken: dict[str, Taken]) -> None:
        self.fresh = fresh
        self.taken = taken

    def delegated(self, at: ast.YieldFrom, source: ast.expr, node: ast.stmt) -> ast.For:
        by = Taken(at, f"yield from {source_text(source)}", source_text(source), Taking.HANDS_OUT)
        generator, (item,) = bound_names(source, 1, self.fresh, self.taken, by)
        body = placed(ast.Expr(placed(ast.Yield(item), at)), node)
        loop = placed(ast.For(generator.target, source, [body], []), node)
        vars(loop)[DELEGATES] = True
        return loop

    def visit_Expr(self, node: ast.Expr) -> ast.stmt:
        if isinstance(node.value, ast.YieldFrom):
            return self.delegated(node.value, node.value.value, node)
        self.generic_visit(node)
        return node

    def given(self, node: ast.Assign | ast.AnnAssign | ast.AugAssign | ast.Return) -> ast.stmt | list[ast.stmt]:
        at = node.value
        updates = isinstance(node, ast.AugAssign) and not isinstance(node.target, ast.Name)
        if not isinstance(at, ast.YieldFrom) or updates:
            self.generic_visit(node)
            return node
        source = at.value
        if isinstance(source, ast.Name):
            node.value = called("$stopped", [loaded(source.id, source)], at)
            return [self.delegated(at, source, node), node]
        loop = self.delegated(at, source, node)
        assert isinstance(loop.target, ast.Name)
        node.value = called("$returned", [loaded(loop.target.id, source)], at)
        loop.orelse = [node]
        return loop

    visit_Assign = given
    visit_AnnAssign = given
    visit_AugAssign = given
    visit_Return = given

    def visit_YieldFrom(self, node: ast.YieldFrom) -> ast.expr:
        raise error_at(
            node,
            Code.INVALID_GENERATOR,
            "`yield from` stands alone, or gives its value to one name or to `return`",
            help_only(f"write `value = {source_text(node)}` on the line before, and use `value` here"),
        )


def stops_itself(node: ast.AST, runs: Container[str]) -> bool:
    if isinstance(node, ast.Raise) and node.exc is not None:
        return called_name(node.exc) == "StopIteration" or named(node.exc, ("StopIteration",))
    if not isinstance(node, ast.Call):
        return False
    return named(node.func, runs) or (isinstance(node.func, ast.Attribute) and node.func.attr in runs)


class StopReads(Transformer):
    def __init__(self, stop: str, held: str) -> None:
        self.stop = stop
        self.held = held
        self.found: list[ast.expr] = []

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        if node.attr != "value" or not named(node.value, (self.stop,)) or not isinstance(node.ctx, ast.Load):
            self.generic_visit(node)
            return node
        self.found.append(node)
        return loaded(self.held, node)


class StopValues(Transformer):
    def __init__(self, fresh: Callable[[], str], runs: Container[str]) -> None:
        self.fresh = fresh
        self.runs = runs

    def visit_Try(self, node: ast.Try) -> ast.Try:
        self.generic_visit(node)
        for handler in node.handlers:
            caught = caught_classes(handler)
            if handler.name is not None and len(caught) == 1 and named(caught[0], ("StopIteration",)):
                self.settle(node, handler, handler.name)
        return node

    def settle(self, node: ast.Try, handler: ast.ExceptHandler, stop: str) -> None:
        reads = StopReads(stop, f"$r{self.fresh()}")
        body: list[ast.stmt] = [reads.visit(s) for s in handler.body]
        if reads.found:
            at = reads.found[0]
            ended = called("$stopped", [self.ended(node, at)], at)
            handler.body = [assigning(reads.held, ended, at), *body]

    def ended(self, node: ast.Try, at: ast.expr) -> ast.expr:
        parts = [part for s in node.body for part in walk(s)]
        other = next((part for part in parts if stops_itself(part, self.runs)), None)
        if other is not None:
            raise error_at(
                at,
                Code.INVALID_GENERATOR,
                f"`{source_text(at)}` may come from `{source_text(other)}`, which this `try` also runs",
                help_only("move it out of the `try`, and leave `next(it)` there"),
            )
        given = [p.args[0] for p in parts if isinstance(p, ast.Call) and calls_builtin(p, "next") and len(p.args) == 1]
        names = {e.id: e for e in given if isinstance(e, ast.Name)}
        if len(names) != 1 or not all(isinstance(e, ast.Name) for e in given):
            raise error_at(
                at,
                Code.INVALID_GENERATOR,
                f"`{source_text(at)}` is what one generator returned, and this `try` does not tell which one",
                help_only("call `next(it)` in the `try`, with one variable that holds the generator"),
            )
        return copied(given[0])
