import ast
from collections.abc import Callable, Container, Iterable
from collections.abc import Set as AbstractSet
from dataclasses import dataclass, replace
from functools import cached_property
from typing import TypeGuard

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.middle.function_names import FIELD_LOCAL, PART_LOCAL, field_local
from typethon.middle.natives import COUNTED, UNPACKED
from typethon.middle.program import Taken, Taking, taken_from
from typethon.middle.special import BINARY, COMPARING, REFLECTED, UNARY
from typethon.syntax.annotation_parts import generic_name, unquoted
from typethon.syntax.astutil import placed
from typethon.syntax.calls import call_args, calls_builtin, empty_table, method_call, starred
from typethon.syntax.comprehensions import items_written, stored_pair
from typethon.syntax.contracts import contract_of
from typethon.syntax.declarations import annotated_fields, field_name
from typethon.syntax.expressions import bool_literal, impure, int_literal, named, string_literal
from typethon.syntax.names import free_attribute, loaded_names, read_names, rebound_name, without_names
from typethon.syntax.new_nodes import assigning, called, called_method, indexed, loaded, store_name
from typethon.syntax.scopes import Comprehension, global_names, parameter_names
from typethon.syntax.statements import assigned_names, assigned_targets, follow, late_value, paired, unpack_iterator
from typethon.syntax.substitution import Replaced
from typethon.syntax.walk import Transformer, copied, nodes_in, walk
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
    caught: Container[str] = ()
    tables: AbstractSet[str] = frozenset()

    def runs(self, e: ast.AST) -> bool:
        if isinstance(e, ast.Attribute):
            return e.attr in self.getters or named(e.value, self.caught)
        return not self.operators.isdisjoint(methods_run(e))

    def is_table(self, e: ast.expr) -> bool:
        return names_table(e, self.tables)

    def settled(self, e: ast.expr) -> bool:
        return not impure(e) and not any(map(self.runs, walk(e)))

    def repeatable(self, e: ast.expr) -> bool:
        return simple_root(e, self.getters) is not None and self.settled(e)


NO_READS = Reads((), frozenset())


def is_table(annotation: ast.expr | None) -> bool:
    return annotation is not None and generic_name(contract_of(unquoted(annotation))[1]) == "dict"


def names_table(e: ast.expr, tables: Container[str]) -> bool:
    name = e.id if isinstance(e, ast.Name) else field_local(e.attr) if isinstance(e, ast.Attribute) else ""
    return name in tables


def gives_table(s: ast.AST, fields: Container[str]) -> TypeGuard[ast.Assign | ast.AnnAssign]:
    if isinstance(s, ast.AnnAssign):
        return is_table(s.annotation)
    value = s.value if isinstance(s, ast.Assign) else None
    if value is None or isinstance(value, ast.Dict | ast.DictComp):
        return value is not None
    return calls_builtin(value, "dict") or names_table(value, fields)


def table_names(function: ast.AST, fields: Container[str] = ()) -> set[str]:
    nodes = [*walk(function)]
    params, given = [n for n in nodes if isinstance(n, ast.arg)], [n for n in nodes if gives_table(n, fields)]
    stored = {target for s in given for target in assigned_targets(s)}
    others = {n.id for n in nodes if rebound_name(n) and n not in stored}
    others |= {a.arg for a in params if not is_table(a.annotation)}
    return {*(a.arg for a in params), *(name for s in given for name in assigned_names(s))} - others


def table_fields(classes: list[ast.ClassDef], getters: Container[str]) -> frozenset[str]:
    found = [(field_local(field_name(f)), is_table(f.annotation)) for c in classes for f in annotated_fields(c)]
    for maker in [m for m in methods_of(classes) if m.name == "__init__"]:
        tables = table_names(maker)
        found += [(n.id, n.id in tables) for n in walk(maker) if rebound_name(n) and n.id.startswith(FIELD_LOCAL)]
    others = {name for name, held in found if not held}
    return frozenset(name for name, _ in found if name not in others and name[len(FIELD_LOCAL) :] not in getters)


def reads_among(
    classes: list[ast.ClassDef], functions: Iterable[ast.AST] = (), records: Iterable[ast.ClassDef] = ()
) -> Reads:
    getters = {m.name for m in methods_of(classes) if method_decorator(m) == "property"}
    operators = {m.name for c in classes for m in methods_of([c]) if m.lineno > c.lineno > 0}
    caught = {n.name for n in nodes_in(functions) if isinstance(n, ast.ExceptHandler)}
    tables = table_fields([*classes, *records], getters) if "items" in operators else frozenset[str]()
    return Reads(getters, operators, caught, tables)


def compared(left: ast.expr, op: ast.cmpop, right: ast.expr, node: ast.AST) -> ast.expr:
    return placed(ast.Compare(left, [op], [right]), node)


def length_of(sequence: ast.expr, at: ast.AST) -> ast.Call:
    return called("len", [copied(sequence)], at)


def number(value: int, node: ast.AST) -> ast.expr:
    return placed(ast.Constant(value), node)


def too_few(sequence: ast.expr, count: str, needed: int, node: ast.AST) -> ast.stmt:
    said = f"not enough values to unpack (expected at least {needed}, got "
    shown = placed(ast.FormattedValue(loaded(count, sequence), -1), node)
    message = placed(ast.JoinedStr([placed(ast.Constant(said), node), shown, placed(ast.Constant(")"), node)]), node)
    error = called("ValueError", [message], node)
    short = compared(loaded(count, sequence), ast.Lt(), number(needed, node), node)
    return placed(ast.If(short, [placed(ast.Raise(error), node)], []), node)


def stored_names(target: ast.Tuple, getters: Container[str]) -> set[str]:
    names: set[str] = set()
    for t in target.elts:
        place = t.value if isinstance(t, ast.Starred) else t
        root = simple_root(place, getters)
        names |= {root.id} if root is not None else read_names(place)
    return names


def tuple_target(node: ast.Assign) -> ast.Tuple | None:
    target = node.targets[0]
    return target if len(node.targets) == 1 and isinstance(target, ast.Tuple) else None


class ItemRewriter(Transformer):
    def __init__(self, fresh: Callable[[], str], taken: dict[str, Taken], reads: Reads) -> None:
        self.fresh = fresh
        self.reads = reads
        self.taken = taken


MAPPED = ("map", "filter")


def mapped_call(e: ast.expr, shadowed: Container[str]) -> ast.Call | None:
    if isinstance(e, ast.Call) and named(e.func, MAPPED) and e.func.id not in shadowed:
        return e
    return None


class UnpackedItems(Transformer):
    def __init__(self, shadowed: Container[str]) -> None:
        self.shadowed = shadowed

    def visit_Assign(self, node: ast.Assign) -> ast.stmt:
        value = node.value
        parted = [t.elts for t in node.targets if isinstance(t, ast.Tuple | ast.List)]
        mapped = mapped_call(value, self.shadowed) is not None
        if parted:
            node.value = called("list", [value], value) if mapped else items_written(value)
        if mapped or isinstance(value, ast.GeneratorExp):
            for targets in filter(None, parted):
                unpack_iterator(targets)
        return node


class StarRewriter(ItemRewriter):
    def visit_Assign(self, node: ast.Assign) -> ast.stmt | list[ast.stmt]:
        target = tuple_target(node)
        if target is None:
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
            steps.append(assigning(temp, value, node))
            value = loaded(temp, value)
        after = len(target.elts) - at - 1
        apart = len(steps)
        if at or after:
            count = f"$c{self.fresh()}"
            steps.append(assigning(count, called(UNPACKED, [copied(value)], value), node))
            steps.append(too_few(value, count, at + after, node))
        steps += [self.store(t, self.item(value, k, node)) for k, t in enumerate(target.elts[:at])]
        star = target.elts[at]
        assert isinstance(star, ast.Starred)
        steps.append(self.store(star.value, self.rest(value, at, after, star)))
        for k, t in enumerate(target.elts[at + 1 :], 1):
            steps.append(self.store(t, self.item(value, k - after - 1, node)))
        follow(steps[apart:])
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
        counted = called("enumerate", [copied(sequence)], star)
        end = placed(ast.BinOp(length_of(sequence, sequence), ast.Sub(), number(after, star)), star)
        inside = [
            compared(loaded(index, star), ast.GtE(), number(at, star), star),
            compared(loaded(index, star), ast.Lt(), end, star),
        ]
        return placed(ast.ListComp(loaded(item, star), [ast.comprehension(pair, counted, inside, 0)]), star)


def has_nested(target: ast.Tuple) -> bool:
    return any(isinstance(part, ast.Tuple) for part in target.elts)


def keyed_targets(target: ast.Tuple, value: ast.expr) -> list[tuple[ast.expr, ast.expr]] | None:
    pairs = paired(target, value)
    keyed = [t.value for t in target.elts if isinstance(t, ast.Subscript) and string_literal(t.slice) is not None]
    if pairs is None or len(keyed) != len(target.elts) or not all(isinstance(e, ast.Name) for e in keyed):
        return None
    return None if read_names(value) & {e.id for e in keyed if isinstance(e, ast.Name)} else pairs


def one_by_one(
    pairs: list[tuple[ast.expr, ast.expr]], fresh: Callable[[], str], changing: AbstractSet[str] = frozenset()
) -> list[ast.stmt]:
    kept: list[ast.stmt] = []
    stores: list[ast.stmt] = []
    given = {n.target.id for _, value in pairs for n in walk(value) if isinstance(n, ast.NamedExpr)}
    changed = changing | given | {place.id for place, _ in pairs if isinstance(place, ast.Name)}
    for place, value in pairs:
        held, closed = value, not read_names(value) and not impure(value)
        if not (closed or empty_table(value) or (isinstance(value, ast.Name) and value.id not in changed)):
            name = f"{PART_LOCAL}{fresh()}"
            kept.append(assigning(name, value, value))
            held = loaded(name, value)
        stores.append(placed(ast.Assign([place], held), place))
    return [*kept, *stores]


class NestedTargets(Transformer):
    def __init__(self, fresh: Callable[[], str], function: ast.AST, rebound: AbstractSet[str]) -> None:
        self.fresh = fresh
        self.function = function
        self.rebound = rebound
        self.read = loaded_names(function)
        self.guards = 0

    def guarded(self, node: ast.stmt) -> ast.stmt:
        self.guards += 1
        self.generic_visit(node)
        self.guards -= 1
        return node

    visit_Try = guarded
    visit_TryStar = guarded
    visit_With = guarded
    visit_AsyncWith = guarded

    @cached_property
    def read_later(self) -> set[str]:
        return {name for name in self.read if read_past_loops(name, self.function)}

    @cached_property
    def changing(self) -> AbstractSet[str]:
        return self.rebound | global_names(walk(self.function), ast.Nonlocal)

    def waits(self, part: ast.expr, before: set[str]) -> bool:
        if isinstance(part, ast.Name):
            return (part.id in before and part.id in self.read) or (self.guards > 0 and part.id in self.read_later)
        return isinstance(part, ast.Attribute | ast.Subscript)

    def flat(
        self, target: ast.Tuple, kinds: tuple[type[ast.expr], ...] = ()
    ) -> tuple[ast.Tuple, list[tuple[str, ast.expr]]]:
        parts: list[ast.expr] = []
        later: list[tuple[str, ast.expr]] = []
        before: set[str] = set()
        for part in target.elts:
            if isinstance(part, ast.Tuple) or (later and isinstance(part, kinds) and self.waits(part, before)):
                name = f"{PART_LOCAL}{self.fresh()}"
                parts.append(store_name(name, part))
                later.append((name, part))
            else:
                parts.append(part)
            before |= read_names(part)
        return placed(ast.Tuple(parts, ast.Store()), target), later

    def store(self, name: str, part: ast.expr, given: ast.expr | None, node: ast.AST) -> list[ast.stmt]:
        if isinstance(part, ast.Tuple):
            return self.steps(part, loaded(name, part), node)
        return [placed(ast.Assign([part], given or loaded(name, part)), part)]

    def steps(self, target: ast.Tuple, value: ast.expr, node: ast.AST) -> list[ast.stmt]:
        flat, later = self.flat(target, (ast.Name, ast.Attribute, ast.Subscript))
        given = {part: late_value(target, value, part) for _, part in later if not isinstance(part, ast.Tuple)}
        out: list[ast.stmt] = [placed(ast.Assign([flat], value), node)]
        for name, part in later:
            out += self.store(name, part, given.get(part), node)
        return out

    def visit_Assign(self, node: ast.Assign) -> ast.stmt | list[ast.stmt]:
        self.generic_visit(node)
        target = tuple_target(node)
        if target is None:
            return node
        if calls_builtin(node.value, "range"):
            node.value = called("list", [node.value], node.value)
        pairs = keyed_targets(target, node.value)
        if pairs is not None:
            return one_by_one(pairs, self.fresh, self.changing)
        return self.steps(target, node.value, node) if has_nested(target) else node

    def visit_For(self, node: ast.For) -> ast.stmt:
        self.generic_visit(node)
        if not isinstance(node.target, ast.Tuple) or not has_nested(node.target):
            return node
        flat, later = self.flat(node.target, (ast.Name,))
        unpacked = [step for name, part in later for step in self.store(name, part, None, node)]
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
                    assert isinstance(part, ast.Tuple)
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


def strict(call: ast.Call) -> bool:
    return any(k.arg != "strict" or bool_literal(k.value) is not False for k in call.keywords)


def joined_call(source: ast.Call, part: ast.expr) -> ast.Call | None:
    if not isinstance(part, ast.Call) or not named(part.func, ("zip",)) or starred(part.args):
        return None
    return part if named(source.func, ("enumerate",)) or not (strict(source) or strict(part)) else None


ITEM_VIEWS = ("keys", "values")


def reads_items(e: ast.expr, reads: Reads) -> bool:
    call = method_call(e)
    if call is None or call[1].attr != "items" or call_args(call[0]):
        return False
    return "items" not in reads.operators or reads.is_table(call[1].value)


def paired_items(target: ast.expr, part: ast.expr, reads: Reads) -> ast.expr:
    call = method_call(part)
    if call is None or not reads_items(part, reads) or not reads.repeatable(call[1].value):
        return part
    if not isinstance(target, ast.Name) and not (isinstance(target, ast.Tuple) and len(target.elts) == 2):
        return part
    views: list[ast.expr] = [called_method(copied(call[1].value), name, [], part) for name in ITEM_VIEWS]
    return called("zip", views, part)


def mentions(name: str, nodes: Iterable[ast.AST]) -> set[ast.AST]:
    parts = (n for node in nodes for n in walk(node))
    return {n for n in parts if named(n, (name,)) or (isinstance(n, ast.arg) and n.arg == name)}


def bound_apart(name: str, function: ast.AST) -> set[ast.AST]:
    loops = [n for n in walk(function) if isinstance(n, ast.For) and mentions(name, [n.target])]
    lambdas = [n for n in walk(function) if isinstance(n, ast.Lambda) and name in parameter_names(n.args)]
    makers = [n for n in walk(function) if isinstance(n, ast.ListComp | ast.SetComp | ast.DictComp | ast.GeneratorExp)]
    held = [n for n in makers if any(mentions(name, [g.target]) for g in n.generators)]
    before = [*(n.iter for n in loops), *(n.generators[0].iter for n in held)]
    return mentions(name, [*loops, *lambdas, *held]) - mentions(name, before)


def read_past_loops(name: str, function: ast.AST) -> bool:
    reads = mentions(name, [function]) - bound_apart(name, function)
    return any(isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) for n in reads)


class ItemReads(Transformer):
    def __init__(self, name: str, items: list[ast.expr]) -> None:
        self.name = name
        self.items = items

    def at(self, node: ast.AST) -> int | None:
        if not isinstance(node, ast.Subscript) or not named(node.value, (self.name,)):
            return None
        k = int_literal(node.slice)
        return k if k in range(len(self.items)) and isinstance(node.ctx, ast.Load) else None

    def visit_Subscript(self, node: ast.Subscript) -> ast.expr:
        k = self.at(node)
        if k is not None:
            return placed(copied(self.items[k]), node)
        self.generic_visit(node)
        return node

    def only_reads(self, nodes: list[ast.AST]) -> bool:
        reads = sum(self.at(n) is not None for node in nodes for n in walk(node))
        return reads == len(mentions(self.name, nodes))


def pair_reads(target: ast.expr, value: ast.expr) -> ItemReads | None:
    whole = isinstance(target, ast.Name) and isinstance(value, ast.Tuple)
    return ItemReads(target.id, value.elts) if whole else None


class JoinedLoops(Transformer):
    def __init__(self, fresh: Callable[[], str], taken: dict[str, Taken], reads: Reads = NO_READS) -> None:
        self.fresh = fresh
        self.taken = taken
        self.reads = reads
        self.function: ast.AST | None = None

    def rewrite(self, function: ast.AST) -> None:
        self.function = function
        if "items" in self.reads.operators:
            self.reads = replace(self.reads, tables=self.reads.tables | table_names(function, self.reads.tables))
        self.visit(function)

    def held(self, target: ast.expr, parts: list[ast.expr], made: list[ast.Assign]) -> list[ast.expr]:
        names = [f"$j{self.fresh()}" for _ in parts]
        if isinstance(target, ast.Name) and target.id in self.taken:
            self.taken |= dict.fromkeys(names, self.taken[target.id])
        items: list[ast.expr] = [loaded(name, part) for name, part in zip(names, parts, strict=True)]
        made.append(placed(ast.Assign([target], placed(ast.Tuple(items, ast.Load()), target)), target))
        return [store_name(name, target) for name in names]

    def spread(self, target: ast.expr, source: ast.Call, made: list[ast.Assign]) -> list[ast.expr]:
        counted = [source] if named(source.func, ("enumerate",)) else []
        parts = source.args[: 1 if counted else None]
        whole = isinstance(target, ast.Tuple) and len(target.elts) == len(counted) + len(parts)
        if isinstance(target, ast.Tuple) and whole and not starred(target.elts):
            targets = target.elts
        else:
            targets = self.held(target, [*counted, *parts], made)
        flat = targets[: len(counted)]
        read: list[ast.expr] = []
        for each, part in zip(targets[len(counted) :], parts, strict=True):
            inner = joined_call(source, part)
            flat += [each] if inner is None else self.spread(each, inner, made)
            read += [part] if inner is None or counted else inner.args
        source.args[: len(parts)] = read
        return flat

    def joined(self, target: ast.expr, source: ast.expr) -> tuple[ast.Tuple, list[ast.Assign]] | None:
        if not isinstance(source, ast.Call):
            return None
        made: list[ast.Assign] = []
        if isinstance(target, ast.Name) and self.reads is not NO_READS and reads_items(source, self.reads):
            return placed(ast.Tuple(self.held(target, [source, source], made), ast.Store()), target), made
        if not named(source.func, ("zip", "enumerate")):
            return None
        if isinstance(target, ast.Tuple):
            pairs = zip(target.elts[named(source.func, ("enumerate",)) :], source.args, strict=False)
            for at, (each, part) in enumerate(pairs):
                source.args[at] = paired_items(each, part, self.reads)
        plain = isinstance(target, ast.Tuple) and all(joined_call(source, part) is None for part in source.args)
        if plain or not source.args or starred(source.args):
            return None
        flat = self.spread(target, source, made)
        return placed(ast.Tuple(flat, ast.Store()), target), made[::-1]

    def visit_For(self, node: ast.For) -> ast.stmt:
        self.generic_visit(node)
        found = self.joined(node.target, node.iter)
        if found is not None:
            node.target, made = found
            node.body = [*(s for s in made if not self.apart(s, node)), *node.body]
        return node

    def apart(self, s: ast.Assign, loop: ast.For) -> bool:
        items = pair_reads(s.targets[0], s.value)
        if items is None or self.function is None or not items.only_reads([*loop.body]):
            return False
        within = mentions(items.name, loop.body)
        if mentions(items.name, [self.function]) - within - bound_apart(items.name, self.function):
            return False
        loop.body = [items.visit(step) for step in loop.body]
        return True

    def generators(self, g: ast.comprehension) -> list[ast.comprehension]:
        found = None if g.is_async else self.joined(g.target, g.iter)
        if found is None:
            return [g]
        target, made = found
        held = [ast.comprehension(s.targets[0], placed(ast.List([s.value], ast.Load()), s), [], 0) for s in made]
        loops = [ast.comprehension(target, g.iter, [], 0), *held]
        loops[-1].ifs = g.ifs
        return loops

    def comprehension(self, node: Comprehension) -> ast.expr:
        self.generic_visit(node)
        written = {*node.generators}
        node.generators = [loop for g in node.generators for loop in self.generators(g)]
        for loop in [g for g in node.generators[1:] if g not in written and isinstance(g.iter, ast.List)]:
            self.take_apart(node, loop)
        return node

    def take_apart(self, node: Comprehension, loop: ast.comprehension) -> None:
        assert isinstance(loop.iter, ast.List)
        items = pair_reads(loop.target, loop.iter.elts[0])
        if items is None:
            return
        at = node.generators.index(loop)
        rest = [*node.generators[:at], *node.generators[at + 1 :]]
        results = [node.key, node.value] if isinstance(node, ast.DictComp) else [node.elt]
        if mentions(items.name, node.generators[:at]) or not items.only_reads([*results, *loop.ifs, *rest]):
            return
        rest[at - 1].ifs = [*rest[at - 1].ifs, *loop.ifs]
        node.generators = rest
        items.generic_visit(node)

    visit_ListComp = visit_SetComp = visit_DictComp = visit_GeneratorExp = comprehension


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


class SpreadCalls(Transformer):
    def __init__(self, fresh: Callable[[], str], defined: Container[str], methods: Container[str]) -> None:
        self.fresh = fresh
        self.defined = defined
        self.methods = methods

    def runs(self, e: ast.expr) -> TypeGuard[ast.Call]:
        method = method_call(e)
        by_method = method is not None and method[1].attr in self.methods and isinstance(method[1].value, ast.Name)
        return isinstance(e, ast.Call) and (by_method or named(e.func, self.defined))

    def visit_Expr(self, node: ast.Expr | ast.Assign | ast.AnnAssign | ast.Return) -> ast.stmt | list[ast.stmt]:
        call = node.value.value if isinstance(node.value, ast.Await) else node.value
        if call is None or not self.runs(call):
            return node
        steps: list[ast.stmt] = []
        for at, given in enumerate(call.args):
            if isinstance(given, ast.Starred) and self.runs(given.value):
                name = f"$t{self.fresh()}"
                steps.append(assigning(name, given.value, given.value))
                call.args[at] = placed(ast.Starred(loaded(name, given.value), ast.Load()), given)
            elif not isinstance(given, ast.Constant):
                break
        return [*steps, node] if steps else node

    visit_Assign = visit_AnnAssign = visit_Return = visit_Expr
