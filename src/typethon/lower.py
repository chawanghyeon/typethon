import ast
import copy
from collections.abc import Callable, Container
from dataclasses import dataclass, field
from functools import partial
from typing import TypeGuard

from typethon.astutil import (
    Comprehension,
    Renamed,
    annotated_assign,
    as_list,
    called,
    called_name,
    field_name,
    generic_params,
    impure,
    is_literal,
    is_method,
    loaded,
    named,
    names_of,
    placed,
    read_names,
    rows_listed,
    sole_argument,
    source_text,
    starred,
    store_name,
    whole,
    write_as,
)
from typethon.async_loops import lower_async_loops
from typethon.builtin_lowering import BuiltinRewriter
from typethon.choices import ChoiceRewriter
from typethon.class_attributes import AttributeReads, lower_class_attributes
from typethon.class_shape import INIT_RETURNS, field_names, initializer, is_field, method_decorator, methods_of
from typethon.closures import Lifted, lift_closures
from typethon.codes import Code
from typethon.contexts import Managers, collect_managers, lower_with
from typethon.dataclass_init import POST_INIT, add_initializers, add_orderings, post_init, prepare_dataclasses
from typethon.dataclass_shape import is_keyword_only
from typethon.declared import declare_before_assignment
from typethon.errors import Diagnostics, error_at, help_only
from typethon.file_lowering import lower_files
from typethon.inherit import Copies, declared_fields, duplicate, inherit_classes
from typethon.markers import SETTER
from typethon.program import FIELD_LOCAL, UNFINISHED, Keyed, Taken, Taking, field_local, taken_from
from typethon.resolve import Substitute, local_names
from typethon.syntax import BUILTINS, Module, is_callable, is_generic, yields
from typethon.system_rewrite import SystemRewriter, SystemScope, logs_to_stdout
from typethon.templates import TemplateRewriter
from typethon.types import BUILTIN_CLASSES
from typethon.unpacking import NestedTargets, StarRewriter, assigned, compared, simple_root

KEYED = ("sorted", "min", "max")
NOT_A_KEY = "`key` takes a lambda or the name of a function"
LOOP_ONLY = ("range", "enumerate", "zip", "reversed")
DICT_VIEWS = ("items", "keys", "values")
CONSUMERS = ("sorted", "set", "frozenset", "sum", "min", "max", "any", "all")
KEY_CONSUMERS = ("list", "tuple", "sorted", "set", "frozenset")
SHARED_DISPLAYS = (ast.List, ast.Dict, ast.Set, ast.ListComp, ast.DictComp, ast.SetComp)
MAPPED = ("map", "filter")
READS_ITEMS = (*CONSUMERS, "list", "tuple", "dict")


def keyed_name(node: ast.Call, callables: Container[str]) -> str | None:
    f = node.func
    if isinstance(f, ast.Name) and f.id in KEYED:
        return f.id
    if not isinstance(f, ast.Attribute) or f.attr != "sort":
        return None
    key = next((kw.value for kw in node.keywords if kw.arg == "key"), None)
    function = isinstance(key, ast.Lambda) or named(key, callables)
    return "sort" if function else None


def key_function(key: ast.expr, fresh: Callable[[], str]) -> tuple[str, ast.expr]:
    if isinstance(key, ast.Lambda):
        a = key.args
        if len(a.args) != 1 or a.posonlyargs or a.kwonlyargs or a.vararg or a.kwarg or a.defaults:
            raise error_at(key, Code.INVALID_ARGUMENTS, "a key lambda takes exactly one parameter")
        return a.args[0].arg, key.body
    if not isinstance(key, ast.Name):
        raise error_at(key, Code.INVALID_ARGUMENT_TYPE, NOT_A_KEY)
    param = f"$k{fresh()}"
    call = ast.Call(func=key, args=[loaded(param, key)], keywords=[])
    return param, placed(call, key)


def default_of(node: ast.Call, name: str, getters: Container[str]) -> ast.expr | None:
    kw = next((k for k in node.keywords if k.arg == "default"), None)
    if kw is None or name not in ("min", "max"):
        return None
    value = kw.value
    pure = isinstance(value, ast.Name) or is_literal(value)
    if len(node.args) != 1 or simple_root(node.args[0], getters) is None or not pure:
        raise error_at(
            value,
            Code.INVALID_ARGUMENTS,
            f"`{name}` with a key and a default takes a variable, a field or a list element, and a constant or a name "
            "as the default, because the default is only read for an empty list",
        )
    node.keywords.remove(kw)
    return value


def sorted_root(receiver: ast.expr, param: str, body: ast.expr, getters: Container[str]) -> None:
    root = simple_root(receiver, getters)
    if root is None:
        raise error_at(receiver, Code.INVALID_CALL, "`sort` with a key sorts a variable, a field or a list element")
    for n in ast.walk(body):
        if isinstance(n, ast.Name) and n.id == root.id != param:
            raise error_at(
                n,
                Code.BORROW_CONFLICT,
                f"the key reads `{n.id}`, which CPython empties while `sort` runs",
                help_only("use `sorted`"),
            )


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
        raise error_at(
            value,
            Code.SHARED_REFERENCE,
            "`dict.fromkeys` stores the same object under every key in CPython",
            help_only("write the comprehension `{k: ... for k in xs}`, which builds one for each key"),
        )
    if impure(value):
        raise error_at(
            value,
            Code.INVALID_ARGUMENTS,
            "`dict.fromkeys` takes a constant or a variable as its value, as it evaluates the value once",
            help_only("keep the value in a variable first"),
        )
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
    return placed(ast.ListComp(whole(loads, source), [generator]), source)


def entries_of(source: ast.expr, fresh: Callable[[], str], taken: dict[str, Taken], by: Taken) -> ast.DictComp:
    if isinstance(source, ast.GeneratorExp) and isinstance(source.elt, ast.Tuple) and len(source.elt.elts) == 2:
        return ast.DictComp(*source.elt.elts, source.generators)
    generator, (key, value) = bound_names(source, 2, fresh, taken, by)
    return ast.DictComp(key, value, [generator])


UNSUPPORTED_PATTERNS = {
    "MatchMapping": "a mapping pattern is not supported yet; look the keys up with `in` and `get`",
    "MatchStar": "a starred pattern is not supported yet; a tuple pattern lists every item",
}
Binding = tuple[str, ast.expr, ast.pattern]


@dataclass(frozen=True)
class Matched:
    node: ast.Match
    subject: ast.expr | None
    otherwise: ast.If | None = None


def conjunction(tests: list[ast.expr], node: ast.AST) -> ast.expr:
    if not tests:
        return placed(ast.Constant(True), node)
    return tests[0] if len(tests) == 1 else placed(ast.BoolOp(ast.And(), tests), node)


def element(at: Callable[[], ast.expr], index: int, node: ast.AST) -> ast.expr:
    return placed(ast.Subscript(at(), ast.Constant(index), ast.Load()), node)


def attribute(at: Callable[[], ast.expr], name: str, node: ast.AST) -> ast.expr:
    return placed(ast.Attribute(at(), name, ast.Load()), node)


@dataclass
class ClassPatterns:
    match_args: dict[str, list[str] | None]
    tests: set[ast.Call]

    def keywords(self, p: ast.MatchClass, cls: str) -> list[tuple[str, ast.pattern]]:
        names = self.match_args[cls]
        if p.patterns and names is None:
            raise error_at(
                p,
                Code.INVALID_PATTERN,
                f"`{cls}` has no `__match_args__`, which only `@dataclass` writes, so its pattern takes no positions",
                help_only(f"name the fields, like `{cls}(field=...)`"),
            )
        if len(p.patterns) > len(names or []):
            raise error_at(p, Code.INVALID_PATTERN, f"`{cls}` takes at most {len(names or [])} positional patterns")
        attrs = [*(names or [])[: len(p.patterns)], *p.kwd_attrs]
        repeated = next((a for k, a in enumerate(attrs) if a in attrs[:k]), None)
        if repeated is not None:
            raise error_at(p, Code.INVALID_PATTERN, f"the pattern matches `{cls}.{repeated}` twice")
        p.kwd_attrs, p.kwd_patterns, p.patterns = attrs, [*p.patterns, *p.kwd_patterns], []
        return list(zip(attrs, p.kwd_patterns, strict=True))


def whole_value(p: ast.MatchClass, cls: str) -> ast.pattern:
    if p.kwd_patterns or len(p.patterns) > 1:
        raise error_at(
            p,
            Code.INVALID_PATTERN,
            f"`{cls}(...)` takes at most one pattern in parentheses, which matches the whole value",
            help_only(f"write `{cls}(name)` to capture the value, or compare it in a guard"),
        )
    return p.patterns[0] if p.patterns else placed(ast.MatchAs(), p)


class PatternLowering:
    def __init__(self, subject: ast.expr, classes: ClassPatterns) -> None:
        self.subject = subject
        self.classes = classes
        self.copies: list[ast.expr] = []

    def access(self) -> ast.expr:
        self.copies.append(copy.deepcopy(self.subject))
        return self.copies[-1]

    def lower(self, p: ast.pattern, at: Callable[[], ast.expr]) -> tuple[list[ast.expr], list[Binding]]:
        kind = type(p).__name__
        if kind in UNSUPPORTED_PATTERNS:
            raise error_at(p, Code.UNSUPPORTED_SYNTAX, UNSUPPORTED_PATTERNS[kind])
        return getattr(self, f"lower_{kind}")(p, at)

    def lower_MatchValue(self, p: ast.MatchValue, at: Callable[[], ast.expr]) -> tuple[list[ast.expr], list[Binding]]:
        return [compared(at(), ast.Eq(), p.value, p)], []

    def lower_MatchSingleton(
        self, p: ast.MatchSingleton, at: Callable[[], ast.expr]
    ) -> tuple[list[ast.expr], list[Binding]]:
        op = ast.Is() if p.value is None else ast.Eq()
        return [compared(at(), op, placed(ast.Constant(p.value), p), p)], []

    def lower_MatchAs(self, p: ast.MatchAs, at: Callable[[], ast.expr]) -> tuple[list[ast.expr], list[Binding]]:
        tests, binds = ([], []) if p.pattern is None else self.lower(p.pattern, at)
        return tests, binds if p.name is None else [*binds, (p.name, at(), p)]

    def lower_MatchOr(self, p: ast.MatchOr, at: Callable[[], ast.expr]) -> tuple[list[ast.expr], list[Binding]]:
        options: list[ast.expr] = []
        for alternative in p.patterns:
            tests, binds = self.lower(alternative, at)
            if binds:
                raise error_at(
                    binds[0][2],
                    Code.UNSUPPORTED_SYNTAX,
                    "a pattern joined by `|` cannot bind a name yet",
                    help_only("write one case per alternative"),
                )
            options.append(conjunction(tests, alternative))
        return [placed(ast.BoolOp(ast.Or(), options), p)], []

    def class_test(self, p: ast.pattern, at: Callable[[], ast.expr], cls: str) -> ast.Call:
        test = placed(ast.Call(loaded("isinstance", p), [at(), loaded(cls, p)], []), p)
        self.classes.tests.add(test)
        return test

    def lower_MatchClass(self, p: ast.MatchClass, at: Callable[[], ast.expr]) -> tuple[list[ast.expr], list[Binding]]:
        if not isinstance(p.cls, ast.Name) or p.cls.id not in (*self.classes.match_args, *BUILTIN_CLASSES):
            raise error_at(
                p.cls,
                Code.UNSUPPORTED_SYNTAX,
                "a class pattern names a builtin type or a class the program defines",
                help_only("compare the value in a guard, like `case x if x > 0:`"),
            )
        test = self.class_test(p, at, p.cls.id)
        tests: list[ast.expr] = [test]
        binds: list[Binding] = []
        if p.cls.id in BUILTIN_CLASSES:
            whole = self.lower(whole_value(p, p.cls.id), at)
            return [test, *whole[0]], whole[1]
        for name, item in self.classes.keywords(p, p.cls.id):
            more_tests, more_binds = self.lower(item, partial(attribute, at, name, item))
            tests += more_tests
            binds += more_binds
        return tests, binds

    def lower_MatchSequence(
        self, p: ast.MatchSequence, at: Callable[[], ast.expr]
    ) -> tuple[list[ast.expr], list[Binding]]:
        tests: list[ast.expr] = [self.class_test(p, at, "tuple")]
        binds: list[Binding] = []
        for index, item in enumerate(p.patterns):
            more_tests, more_binds = self.lower(item, partial(element, at, index, item))
            tests += more_tests
            binds += more_binds
        return tests, binds


class MatchRewriter(ast.NodeTransformer):
    def __init__(
        self, fresh: Callable[[], str], matches: dict[ast.If, Matched], classes: ClassPatterns, getters: set[str]
    ) -> None:
        self.fresh = fresh
        self.getters = getters
        self.matches = matches
        self.classes = classes

    def visit_Match(self, node: ast.Match) -> list[ast.stmt]:
        self.generic_visit(node)
        before: list[ast.stmt] = []
        guards = [case.guard for case in node.cases if case.guard is not None]
        if simple_root(node.subject, self.getters) is None or any(impure(g) for g in guards):
            temp = f"$m{self.fresh()}"
            before.append(placed(ast.Assign([store_name(temp, node.subject)], node.subject), node))
            node.subject = loaded(temp, node.subject)
        lowering = PatternLowering(node.subject, self.classes)
        arms = [arm(lowering, case) for case in node.cases]
        orelse: list[ast.stmt] = []
        if len(arms) > 1 and node.cases[-1].guard is None:
            orelse = arms.pop()[1]
        ifs = [placed(ast.If(test, body, []), test) for test, body in arms]
        for outer, inner in zip(ifs, [*ifs[1:], None], strict=True):
            outer.orelse = [inner] if inner is not None else orelse
        chain = ifs[0]
        ast.fix_missing_locations(chain)
        kept = {id(n) for n in ast.walk(chain)}
        subject = next((c for c in lowering.copies if id(c) in kept), None)
        self.matches[chain] = Matched(node, subject, ifs[-1] if orelse else None)
        return [*before, chain]


def arm(lowering: PatternLowering, case: ast.match_case) -> tuple[ast.expr, list[ast.stmt]]:
    tests, binds = lowering.lower(case.pattern, lowering.access)
    if case.guard is not None:
        names = [n for n in ast.walk(case.guard) if isinstance(n, ast.Name)]
        tests.append(Substitute(names, {name: value for name, value, _ in binds}, {}).visit(case.guard))
    stores = [assigned(name, value, node) for name, value, node in binds]
    return conjunction(tests, case.pattern), [*stores, *case.body]


class ChainRewriter(ast.NodeTransformer):
    def __init__(self, fresh: Callable[[], str], chained: dict[str, ast.Assign]) -> None:
        self.fresh = fresh
        self.chained = chained

    def visit_Assign(self, node: ast.Assign) -> ast.stmt | list[ast.stmt]:
        if len(node.targets) == 1:
            return node
        temp = f"$t{self.fresh()}"
        self.chained[temp] = node
        value = ast.Assign([store_name(temp, node)], node.value)
        stores = [ast.Assign([target], loaded(temp, node.value)) for target in node.targets]
        return [placed(s, node) for s in [value, *stores]]


def text_of(value: ast.expr, node: ast.AST) -> ast.expr:
    return placed(ast.Call(loaded("str", node), [value], []), node)


class MapRewriter(ast.NodeTransformer):
    def __init__(self, fresh: Callable[[], str], shadowed: Container[str]) -> None:
        self.fresh = fresh
        self.shadowed = shadowed

    def mapped(self, e: ast.expr) -> ast.Call | None:
        if isinstance(e, ast.Call) and named(e.func, MAPPED) and e.func.id not in self.shadowed:
            return e
        return None

    def is_map(self, call: ast.Call) -> bool:
        return named(call.func, ("map",))

    def applied(self, call: ast.Call) -> tuple[str, ast.expr, ast.expr]:
        assert isinstance(call.func, ast.Name)
        name = call.func.id
        if len(call.args) != 2 or call.keywords:
            raise error_at(call, Code.INVALID_ARGUMENTS, f"`{name}` takes a function and one iterable")
        function, source = call.args
        if not isinstance(function, ast.Lambda | ast.Name):
            raise error_at(function, Code.INVALID_ARGUMENT_TYPE, f"`{name}` takes a lambda or the name of a function")
        param, body = key_function(function, self.fresh)
        return param, body, source

    def generator(self, call: ast.Call) -> ast.GeneratorExp:
        param, body, source = self.applied(call)
        picks = not self.is_map(call)
        loop = ast.comprehension(store_name(param, call), source, [body] if picks else [], 0)
        return placed(ast.GeneratorExp(loaded(param, call) if picks else body, [loop]), call)

    def visit_Call(self, node: ast.Call) -> ast.expr:
        reads = named(node.func, READS_ITEMS) or is_method(node, "join")
        call = self.mapped(node.args[0]) if reads and node.args else None
        if call is not None:
            node.args[0] = self.generator(call)
        self.generic_visit(node)
        if self.mapped(node) is not None:
            raise error_at(
                node,
                Code.INVALID_CALL,
                f"`{source_text(node.func)}(...)` can only be read where it is written, by a `for` loop, a "
                "comprehension or a function such as `list`, `sum` or `join`; write the generator expression "
                "`(f(x) for x in xs)` or a list comprehension",
            )
        return node

    def mapped_source(self, loop: ast.For | ast.comprehension) -> ast.Call | None:
        loop.iter = rows_listed(loop.iter)
        return self.mapped(loop.iter)

    def visit_For(self, node: ast.For) -> ast.stmt:
        call = self.mapped_source(node)
        if call is None:
            self.generic_visit(node)
            return node
        param, body, source = self.applied(call)
        loop = f"$m{self.fresh()}"
        body = Renamed(param, loop).visit(body)
        value = body if self.is_map(call) else loaded(loop, call)
        steps: list[ast.stmt] = [placed(ast.Assign([node.target], value), node), *node.body]
        if not self.is_map(call):
            steps = [placed(ast.If(body, steps, []), node)]
        made = ast.For(store_name(loop, node), source, steps, node.orelse)
        self.generic_visit(made)
        return placed(made, node)

    def comprehension(self, node: Comprehension) -> ast.expr:
        node.generators = [part for g in node.generators for part in self.expanded(g)]
        self.generic_visit(node)
        return node

    visit_ListComp = visit_SetComp = visit_DictComp = visit_GeneratorExp = comprehension

    def expanded(self, g: ast.comprehension) -> list[ast.comprehension]:
        call = self.mapped_source(g)
        if call is None:
            return [g]
        param, body, source = self.applied(call)
        shadowed = read_names(g.target) & (read_names(body) - {param})
        if shadowed:
            raise error_at(
                g.target,
                Code.NAME_CONFLICT,
                f"the function given to `{'map' if self.is_map(call) else 'filter'}` reads another `{min(shadowed)}`",
                help_only("give this loop variable another name"),
            )
        if self.is_map(call):
            loop = f"$m{self.fresh()}"
            single = placed(ast.List([Renamed(param, loop).visit(body)], ast.Load()), call)
            return [
                ast.comprehension(store_name(loop, call), source, [], 0),
                ast.comprehension(g.target, single, g.ifs, 0),
            ]
        if not isinstance(g.target, ast.Name):
            raise error_at(g.target, Code.INVALID_LOOP, "a loop over `filter` needs one loop variable")
        test = Renamed(param, g.target.id).visit(body)
        return [ast.comprehension(g.target, source, [test, *g.ifs], 0)]


class IterableRewriter(ast.NodeTransformer):
    def __init__(self, fresh: Callable[[], str], taken: dict[str, Taken], yielding: Container[str]) -> None:
        self.fresh = fresh
        self.taken = taken
        self.yielding = yielding

    def iterated(self, e: ast.expr) -> bool:
        if not isinstance(e, ast.Call):
            return False
        f = e.func
        return loop_only(e) or named(f, self.yielding) or (isinstance(f, ast.Attribute) and f.attr in self.yielding)

    def visit_FormattedValue(self, node: ast.FormattedValue) -> ast.FormattedValue:
        self.generic_visit(node)
        if node.conversion == ord("r"):
            call = ast.Call(func=loaded("repr", node.value), args=[node.value], keywords=[])
            node.value, node.conversion = placed(call, node.value), -1
        return node

    def fromkeys(self, node: ast.Call, value: ast.expr) -> ast.DictComp:
        by = taken_from(node, node.args[0], Taking.READS)
        generator, (key,) = bound_names(node.args[0], 1, self.fresh, self.taken, by)
        return placed(ast.DictComp(key, value, [generator]), node)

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
        name = f"$p{self.fresh()}"
        each = ast.comprehension(store_name(name, arg), arg.value, [], 0)
        return placed(ast.Starred(placed(ast.ListComp(text_of(loaded(name, arg), arg), [each]), arg), ast.Load()), arg)

    def printed(self, node: ast.Call) -> ast.Call:
        sep = next((kw.value for kw in node.keywords if kw.arg == "sep"), placed(ast.Constant(" "), node))
        shown = placed(ast.List([self.shown(a) for a in node.args], ast.Load()), node)
        joined = placed(ast.Call(placed(ast.Attribute(sep, "join", ast.Load()), node), [shown], []), node)
        node.args.clear()
        node.args.append(joined)
        node.keywords = [kw for kw in node.keywords if kw.arg != "sep"]
        return node

    def visit_Call(self, node: ast.Call) -> ast.expr:
        if named(node.func, KEY_CONSUMERS) and len(node.args) == 1 and is_fromkeys(node.args[0]):
            inner = node.args[0]
            if len(inner.args) == 1:
                node.args[0] = self.fromkeys(inner, placed(ast.Constant(True), inner))
        self.generic_visit(node)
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
        if named(node.func, ("dict",)) and len(node.args) == 1 and not node.keywords:
            by = taken_from(node, node.args[0], Taking.DICTS)
            return placed(entries_of(node.args[0], self.fresh, self.taken, by), node)
        if isinstance(node.func, ast.Attribute) and node.func.attr == "extend" and len(node.args) == 1:
            node.args[0] = self.extended(node)
        if named(node.func, CONSUMERS) and node.args and self.iterated(node.args[0]):
            by = taken_from(node, node.args[0], consumed(node))
            node.args[0] = items_of(node.args[0], self.fresh, self.taken, by)
        return node

    def extended(self, node: ast.Call) -> ast.expr:
        arg = node.args[0]
        if isinstance(arg, ast.GeneratorExp):
            return placed(ast.ListComp(arg.elt, arg.generators), arg)
        if self.iterated(arg):
            return placed(items_of(arg, self.fresh, self.taken, taken_from(node, arg, Taking.HANDS_OUT)), arg)
        return arg

    def listed_items(self, node: ast.Call) -> ast.ListComp:
        arg = node.args[0]
        if isinstance(arg, ast.GeneratorExp):
            return placed(ast.ListComp(arg.elt, arg.generators), node)
        return placed(items_of(arg, self.fresh, self.taken, taken_from(node, arg, Taking.LISTS)), node)


class YieldFromRewriter(ast.NodeTransformer):
    def __init__(self, fresh: Callable[[], str], taken: dict[str, Taken]) -> None:
        self.fresh = fresh
        self.taken = taken

    def visit_Expr(self, node: ast.Expr) -> ast.stmt:
        if not isinstance(node.value, ast.YieldFrom):
            return node
        source = node.value.value
        by = Taken(node.value, f"yield from {source_text(source)}", source_text(source), Taking.HANDS_OUT)
        generator, (item,) = bound_names(source, 1, self.fresh, self.taken, by)
        body = placed(ast.Expr(placed(ast.Yield(item), node.value)), node)
        return placed(ast.For(generator.target, source, [body], []), node)


def set_in_init(init: ast.FunctionDef, setters: set[str]) -> None:
    receiver = init.args.args[0].arg if init.args.args else ""
    for n in ast.walk(init):
        if isinstance(n, ast.Attribute) and n.attr in setters and named(n.value, (receiver,)):
            if isinstance(n.ctx, ast.Store):
                raise error_at(
                    n,
                    Code.INVALID_ASSIGNMENT,
                    f"`{n.attr}` is set through its setter, which needs a finished object held in a variable",
                    help_only(f"assign the field behind `{n.attr}` in `__init__`"),
                )


def setter_names(c: ast.ClassDef) -> set[str]:
    methods = methods_of([c])
    properties = {m.name for m in methods if method_decorator(m) == "property"}
    return {m.name.removeprefix(SETTER) for m in methods if m.name.startswith(SETTER)} & properties


def lower_methods(module: Module, errors: Diagnostics) -> None:
    for c in module.classes:
        fields = field_names(c)
        for item in methods_of([c]):
            if method_decorator(item) == "classmethod":
                as_static(item, c.name)
            elif item.name == "__init__":
                set_in_init(item, setter_names(c))
            elif method_decorator(item) == "property" and item.name in fields:
                raise error_at(
                    item,
                    Code.NAME_CONFLICT,
                    f"property `{item.name}` is also a field of `{c.name}`",
                    help_only("rename one"),
                )
    if module.attributes:
        reads = AttributeReads(module, errors)
        for node in [*module.classes, *module.funcs]:
            reads.visit(node)
        errors.abort_if_errors()


def as_static(node: ast.FunctionDef, owner: str) -> None:
    cls = node.args.args.pop(0).arg
    for n in names_of([node], cls):
        n.id = owner
    node.decorator_list = [placed(ast.Name("staticmethod", ast.Load()), node.decorator_list[0])]


class PowCalls(ast.NodeTransformer):
    def visit_Call(self, node: ast.Call) -> ast.expr:
        self.generic_visit(node)
        plain = not node.keywords and not starred(node.args)
        if named(node.func, ("pow",)) and plain and len(node.args) == 2:
            return placed(ast.BinOp(node.args[0], ast.Pow(), node.args[1]), node)
        return node


class KeyRewriter(ast.NodeTransformer):
    def __init__(
        self, fresh: Callable[[], str], keyed: dict[ast.Call, Keyed], callables: Container[str], getters: set[str]
    ) -> None:
        self.fresh = fresh
        self.getters = getters
        self.keyed = keyed
        self.callables = callables

    def visit_Call(self, node: ast.Call) -> ast.expr:
        self.generic_visit(node)
        name = keyed_name(node, self.callables)
        key = next((kw for kw in node.keywords if kw.arg == "key"), None)
        if name is None or key is None:
            return node
        default = default_of(node, name, self.getters)
        param, body = key_function(key.value, self.fresh)
        hidden = None
        if isinstance(node.func, ast.Attribute):
            sorted_root(node.func.value, param, body, self.getters)
            items = copy.deepcopy(node.func.value)
        elif len(node.args) != 1:
            raise error_at(node, Code.INVALID_ARGUMENTS, f"`{name}` with a key takes one list")
        elif name != "sorted" and simple_root(node.args[0], self.getters) is not None:
            items = copy.deepcopy(node.args[0])
        else:
            hidden = (f"$s{self.fresh()}", node.args[0])
            items = loaded(hidden[0], node.args[0])
        target = store_name(param, key.value)
        keys = ast.ListComp(elt=body, generators=[ast.comprehension(target, items, [], 0)])
        key.value = placed(keys, key.value)
        self.keyed[node] = Keyed(keys, hidden)
        if name == "sort" or hidden is not None:
            return node
        source, node.args = node.args[0], []
        picked = placed(ast.Subscript(value=source, slice=node, ctx=ast.Load()), node)
        if default is None:
            return picked
        count = placed(ast.Call(func=loaded("len", node), args=[copy.deepcopy(source)], keywords=[]), node)
        empty = placed(ast.Compare(left=count, ops=[ast.Eq()], comparators=[placed(ast.Constant(0), node)]), node)
        return placed(ast.IfExp(test=empty, body=default, orelse=picked), node)


class SetDefaults(ast.NodeTransformer):
    def __init__(self, entered: set[ast.Subscript]) -> None:
        self.entered = entered

    def visit_Call(self, node: ast.Call) -> ast.expr:
        self.generic_visit(node)
        f = node.func
        if not isinstance(f, ast.Attribute) or f.attr != "setdefault" or len(node.args) != 2 or node.keywords:
            return node
        entry = placed(ast.Subscript(f.value, placed(ast.Tuple(node.args, ast.Load()), node), ast.Load()), node)
        self.entered.add(entry)
        return entry


@dataclass(frozen=True)
class Scope:
    classes: ClassPatterns
    callables: set[str]
    yielding: set[str]
    defined: set[str]
    methods: set[str]
    getters: set[str]
    managers: Managers
    sys_imported: bool
    systems: SystemScope


@dataclass
class Lowered:
    fields: dict[str, list[str]] = field(default_factory=dict)
    assembled: set[ast.Call] = field(default_factory=set)
    chained: dict[str, ast.Assign] = field(default_factory=dict)
    taken: dict[str, Taken] = field(default_factory=dict)
    keyed: dict[ast.Call, Keyed] = field(default_factory=dict)
    unpacked: set[ast.Assign] = field(default_factory=set)
    entered: set[ast.Subscript] = field(default_factory=set)
    copies: Copies = field(default_factory=dict)
    matches: dict[ast.If, Matched] = field(default_factory=dict)
    class_tests: set[ast.Call] = field(default_factory=set)
    lifted: dict[str, Lifted] = field(default_factory=dict)
    templates: dict[str, ast.FunctionDef] = field(default_factory=dict)
    class_templates: dict[str, ast.ClassDef] = field(default_factory=dict)
    lone: set[ast.expr] = field(default_factory=set)
    scope: Scope | None = None
    scopes: set[ast.Try] = field(default_factory=set)


def lower_function(func: ast.FunctionDef, name: str, scope: Scope, lowered: Lowered, fresh: Callable[[], str]) -> None:
    SystemRewriter(scope.systems, local_names(func)).visit(func)
    PowCalls().visit(func)
    declare_before_assignment(func)
    NestedTargets(fresh).visit(func)
    lower_with(func, scope.managers, lowered.scopes, fresh)
    lower_async_loops(func, fresh)
    lower_files(func, scope.sys_imported, fresh)
    MatchRewriter(fresh, lowered.matches, scope.classes, scope.getters).visit(func)
    YieldFromRewriter(fresh, lowered.taken).visit(func)
    ChoiceRewriter(fresh, scope.getters).visit(func)
    BuiltinRewriter(scope.defined | local_names(func)).visit(func)
    TemplateRewriter(lowered.lone).visit(func)
    ChainRewriter(fresh, lowered.chained).visit(func)
    StarRewriter(fresh, lowered.taken, scope.getters).visit(func)
    MapRewriter(fresh, scope.defined | local_names(func)).visit(func)
    IterableRewriter(fresh, lowered.taken, scope.yielding).visit(func)
    KeyRewriter(fresh, lowered.keyed, scope.callables | callable_names(func), scope.getters).visit(func)
    if "setdefault" not in scope.methods:
        SetDefaults(lowered.entered).visit(func)
    lift_closures(func, name, fresh, scope.defined, lowered.lifted)


class FieldLocals(ast.NodeTransformer):
    def __init__(self, receiver: str) -> None:
        self.receiver = receiver
        self.assigned: dict[str, ast.Attribute] = {}

    def names_class(self, node: ast.Attribute) -> bool:
        call = node.value
        if not isinstance(call, ast.Call) or called_name(call) != "type" or node.attr != "__name__":
            return False
        return named(sole_argument(call), (self.receiver,))

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        if self.names_class(node):
            assert isinstance(node.value, ast.Call)
            node.value.args = [loaded(UNFINISHED, node)]
            return node
        if not named(node.value, (self.receiver,)):
            self.generic_visit(node)
            return node
        if isinstance(node.ctx, ast.Store):
            first = self.assigned.setdefault(node.attr, node)
            if (node.lineno, node.col_offset) < (first.lineno, first.col_offset):
                self.assigned[node.attr] = node
        return placed(ast.Name(field_local(node.attr), node.ctx), node)

    def visit_Name(self, node: ast.Name) -> ast.expr:
        if node.id == self.receiver:
            raise error_at(
                node,
                Code.UNBOUND_VARIABLE,
                f"`{node.id}` is used whole before `__init__` returns",
                help_only("read its fields instead"),
            )
        return node

    def visit_Return(self, node: ast.Return) -> ast.stmt:
        if node.value is not None:
            raise error_at(node.value, Code.INVALID_RETURN_TYPE, INIT_RETURNS)
        return node


NEW_OBJECT = FIELD_LOCAL


class Assembled(ast.NodeTransformer):
    def __init__(self, cls: str, fields: list[str], assembled: set[ast.Call], post_init: bool) -> None:
        self.cls = cls
        self.fields = fields
        self.assembled = assembled
        self.post_init = post_init

    def built(self, node: ast.AST) -> ast.Call:
        call = ast.Call(
            func=loaded(self.cls, node), args=[loaded(field_local(f), node) for f in self.fields], keywords=[]
        )
        self.assembled.add(call)
        return placed(call, node)

    def visit_Return(self, node: ast.Return) -> ast.stmt | list[ast.stmt]:
        built = self.built(node)
        if not self.post_init:
            node.value = built
            return node
        call = ast.Call(
            func=placed(ast.Attribute(loaded(NEW_OBJECT, node), POST_INIT, ast.Load()), node), args=[], keywords=[]
        )
        node.value = loaded(NEW_OBJECT, node)
        return [
            placed(ast.Assign([placed(ast.Name(NEW_OBJECT, ast.Store()), node)], built), node),
            placed(ast.Expr(placed(call, node)), node),
            node,
        ]


def lower_constructor(cls: ast.ClassDef, init: ast.FunctionDef, lowered: Lowered) -> None:
    receiver = init.args.args.pop(0).arg
    locals_ = FieldLocals(receiver)
    locals_.visit(init)
    declared = {field_name(item): item for item in cls.body if is_field(item)}
    fields = sorted(
        locals_.assigned, key=lambda name: (locals_.assigned[name].lineno, locals_.assigned[name].col_offset)
    )
    undeclared = [name for name in fields if name not in declared]
    if cls.decorator_list and undeclared:
        raise error_at(
            locals_.assigned[undeclared[0]],
            Code.INVALID_CLASS_DEFINITION,
            f"field `self.{undeclared[0]}` of a dataclass needs an annotation in the class body",
            help_only("the repr and `==` that `@dataclass` writes read only the annotated fields"),
        )
    if cls.decorator_list:
        fields = list(declared)
    missing = [item for name, item in declared.items() if name not in fields]
    if missing:
        name = field_name(missing[0])
        raise error_at(missing[0], Code.UNBOUND_VARIABLE, f"field `self.{name}` is not assigned in `__init__`")
    DeclaredFields({name: item.annotation for name, item in declared.items()}).visit(init)
    lowered.fields[cls.name] = fields
    if not isinstance(init.body[-1], ast.Return | ast.Raise):
        end = ast.Return(None, lineno=init.lineno, end_lineno=init.lineno)
        end.col_offset, end.end_col_offset = init.col_offset + 4, init.col_offset + 4 + len(init.name)
        init.body.append(end)
    Assembled(cls.name, fields, lowered.assembled, post_init(cls) is not None).visit(init)
    init.returns = loaded("Self", init.returns or init)
    init.decorator_list = [loaded("staticmethod", init)]


class DeclaredFields(ast.NodeTransformer):
    def __init__(self, declared: dict[str, ast.expr]) -> None:
        self.declared = declared
        self.seen: set[str] = set()

    def visit_AnnAssign(self, node: ast.AnnAssign) -> ast.stmt:
        self.seen.add(field_name(node))
        return node

    def visit_Assign(self, node: ast.Assign) -> ast.stmt:
        self.generic_visit(node)
        target = node.targets[0]
        if not isinstance(target, ast.Name) or len(node.targets) > 1 or target.id in self.seen:
            return node
        field_name = target.id.removeprefix(FIELD_LOCAL)
        if field_name == target.id or field_name not in self.declared:
            return node
        self.seen.add(target.id)
        return annotated_assign(node, copy.deepcopy(self.declared[field_name]))


def match_args(cls: ast.ClassDef) -> list[str] | None:
    if not cls.decorator_list:
        return None
    return [field_name(item) for item in cls.body if is_field(item) and not is_keyword_only(item)]


def yielding(module: Module) -> set[str]:
    methods = methods_of(module.classes)
    plain = {m.name for m in methods if not yields(m)}
    return {f.name for f in module.funcs if yields(f)} | {m.name for m in methods if yields(m)} - plain


def functions(module: Module) -> list[ast.FunctionDef]:
    return [*module.funcs, *methods_of(module.classes)]


def named_functions(module: Module) -> list[tuple[str, ast.FunctionDef]]:
    methods = [(f"{c.name}.{m.name}", m) for c in module.classes for m in c.body if isinstance(m, ast.FunctionDef)]
    return [*((f.name, f) for f in module.funcs), *methods]


def callable_names(func: ast.FunctionDef) -> set[str]:
    defs = {n.name for n in ast.walk(func) if isinstance(n, ast.FunctionDef)}
    params = {a.arg for a in ast.walk(func) if isinstance(a, ast.arg) and is_callable(a.annotation)}
    return defs | params


def lower_class(cls: ast.ClassDef, lowered: Lowered, fresh: Callable[[], str]) -> list[ast.FunctionDef]:
    init = initializer(cls)
    if init is not None:
        lower_constructor(cls, init, lowered)
    assert lowered.scope is not None
    methods = methods_of([cls])
    for method in methods:
        lower_function(method, f"{cls.name}.{method.name}", lowered.scope, lowered, fresh)
    return methods


def method_templates(cls: ast.ClassDef, free: set[str]) -> dict[str, ast.FunctionDef]:
    return {f"{cls.name}.{m.name}": copy.deepcopy(m) for m in methods_of([cls]) if is_generic(m, free)}


def lower_module(module: Module, fresh: Callable[[], str], errors: Diagnostics) -> Lowered:
    lowered = Lowered()
    for cls in module.classes:
        cls.bases = [b for b in cls.bases if generic_params(b) is None]
    lower_class_attributes(module, errors)
    prepare_dataclasses(module.classes)
    inherit_classes(module, lowered.unpacked, lowered.copies, errors)
    with errors.within():
        add_initializers(module.classes)
        add_orderings(module.classes)
    errors.abort_if_errors()
    with errors.within():
        lower_methods(module, errors)
    managers = Managers()
    with errors.within():
        collect_managers(module, managers)
    generic = [c for c in module.classes if c.name in module.generic_classes]
    lowered.class_templates = {c.name: duplicate(c, lowered.unpacked) for c in generic}
    lowered.templates = {f.name: copy.deepcopy(f) for f in module.funcs if is_generic(f, module.type_vars)}
    for cls in module.classes:
        free = set(module.type_vars) - set(module.generic_classes.get(cls.name, ()))
        lowered.templates |= method_templates(cls, free)
    for cls in module.classes:
        init = initializer(cls)
        if init is not None:
            with errors.within(init):
                lower_constructor(cls, init, lowered)
    errors.abort_if_errors()
    records = {name: declared_fields(c) for name, c in module.records.items()}
    classes = ClassPatterns({c.name: match_args(c) for c in module.classes} | records, lowered.class_tests)
    defined = {f.name for f in module.funcs}
    methods = {m.name for m in methods_of(module.classes)}
    getters = {m.name for m in methods_of(module.classes) if method_decorator(m) == "property"}
    streaming = logs_to_stdout(f for _, f in named_functions(module))
    systems = SystemScope(module.systems, module.loggers, module.executable, streaming)
    lowered.scope = Scope(
        classes, BUILTINS | defined, yielding(module), defined, methods, getters, managers, module.sys, systems
    )
    for name, func in named_functions(module):
        with errors.within(func):
            lower_function(func, name, lowered.scope, lowered, fresh)
    return lowered
