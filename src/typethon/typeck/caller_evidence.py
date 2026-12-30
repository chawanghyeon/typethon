import ast
from collections.abc import Iterator

from typethon.diagnostics.errors import Span, span_of
from typethon.middle.contracts import nameable
from typethon.middle.program import Func, FunctionValue, Param, ParamKind
from typethon.middle.types import NONE, FnT, Type, present
from typethon.syntax.astutil import tree_text
from typethon.syntax.calls import before_star, method_call
from typethon.syntax.expressions import display_items, is_none, leaves, named
from typethon.syntax.names import free_name
from typethon.syntax.scopes import names_module
from typethon.syntax.statements import assigned_target, assigned_value
from typethon.syntax.walk import walk
from typethon.typeck.lineage import method_named
from typethon.typeck.param_evidence import BUILTIN_NAMES, Evidence, Source
from typethon.typeck.param_uses import callee_of, each_value, handed, paired
from typethon.typeck.state import FnCtxt

Given = list[tuple[ast.expr, Param, bool]]
TABLE_READS = {("get", False, None), ("values", True, None), ("items", True, 1)}


def spread_over(callee: Func, e: ast.Call) -> Given:
    found: Given = [(a, p, False) for a, p in paired(callee, e, before_star(e))]
    params = callee.params[1:] if callee.receiver else callee.params
    fixed = sum(p.kind is ParamKind.POSITIONAL for p in params)
    names = {p.name for p in params if p.kind in (ParamKind.POSITIONAL, ParamKind.KEYWORD)}
    for p in params:
        if p.kind is ParamKind.PACKED:
            found += [(a.value, p, True) if isinstance(a, ast.Starred) else (a, p, False) for a in e.args[fixed:]]
        elif p.kind is ParamKind.KWARGS:
            found += [(kw.value, p, kw.arg is None) for kw in e.keywords if kw.arg not in names]
    return found


def table_read(source: Source) -> tuple[ast.expr, ast.expr | None] | None:
    value, looped, at = source
    if isinstance(value, ast.Subscript) and not looped and at is None:
        return value.value, value.slice
    found = method_call(value)
    if found is not None and (found[1].attr, looped, at) in TABLE_READS:
        return found[1].value, found[0].args[0] if found[0].args else None
    return (value, None) if looped and at is None else None


def source_of(evidence: Evidence, e: ast.expr) -> Source:
    sources = evidence.sources.get(evidence.cx.bindings.key(e), []) if isinstance(e, ast.Name) else []
    return sources[0] if len(sources) == 1 else (e, False, None)


def other_key(written: ast.expr | None, read: ast.expr | None) -> bool:
    return isinstance(written, ast.Constant) and isinstance(read, ast.Constant) and written.value != read.value


def items_read(table: ast.expr | None, key: ast.expr | None) -> list[ast.expr]:
    if isinstance(table, ast.Dict):
        return [value for k, value in zip(table.keys, table.values, strict=True) if not other_key(k, key)]
    return [] if table is None else display_items(table)


def function_named(e: ast.expr, local: set[str]) -> str | None:
    if isinstance(e, FunctionValue):
        return None if e.captures else e.func
    return e.id if free_name(e, local) else None


def items_named(cx: FnCtxt, table: ast.expr, local: set[str]) -> list[ast.expr]:
    tables = [part for e in (table.values if isinstance(table, ast.BoolOp) else [table]) for part in leaves(e)]
    values = [cx.module.values[t.id] for t in tables if free_name(t, local) and t.id in cx.module.values]
    return [held for held in map(assigned_value, values) if held is not None]


def functions_held(evidence: Evidence, called: ast.expr, funcs: dict[str, Func]) -> list[Func]:
    cx, read = evidence.cx, table_read(source_of(evidence, called))
    if read is None:
        return []
    table, key = read
    given = table if free_name(table, evidence.local) else source_of(evidence, table)[0]
    held = items_named(cx, given, evidence.local) or ([] if given is table else [given])
    names = [function_named(item, evidence.local) for value in held for item in items_read(value, key)]
    return [funcs[name] for name in names if name is not None and name in funcs]


def replaces(evidence: Evidence, call: ast.Call, a: ast.expr) -> bool:
    around = evidence.parents.get(call)
    target = assigned_target(around) if isinstance(around, ast.Assign) else None
    return target is not None and tree_text(target) == tree_text(a)


class Callers:
    def __init__(self, cx: FnCtxt, loose: dict[str, Func] | None = None) -> None:
        self.cx = cx
        self.funcs = {**cx.funcs, **(loose or {})}
        self.shared: dict[str, Evidence] = {}
        self.calls: dict[str, list[tuple[Evidence, ast.Call]]] = {}
        self.made: dict[str, list[tuple[Evidence, FunctionValue]]] = {}
        self.through: dict[ast.Call, set[str]] = {}
        self.copies: dict[Span, list[Func]] = {}
        self.methods: dict[str, list[Func]] = {}
        for func in self.funcs.values():
            self.copies.setdefault(span_of(func.node), []).append(func)
            if func.owner is not None:
                self.methods.setdefault(func.node.name, []).append(func)
        for func in [f for f in self.funcs.values() if f.node.lineno >= 0]:
            evidence = Evidence(cx, func, self.shared)
            for made in [n for n in walk(evidence.body) if isinstance(n, FunctionValue) and n.captures]:
                self.made.setdefault(made.func, []).append((evidence, made))
            for call in evidence.calls:
                f = call.func
                name = f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else ""
                self.calls.setdefault(name, []).append((evidence, call))
                for held in functions_held(evidence, f, self.funcs):
                    self.calls.setdefault(held.node.name, []).append((evidence, call))
                    self.through.setdefault(call, set()).add(held.name)

    def of(self, func: Func) -> Evidence:
        return self.shared.get(func.name) or Evidence(self.cx, func, self.shared)

    def callee(self, evidence: Evidence, e: ast.Call) -> Func | None:
        found, f = callee_of(self.cx, evidence.func, e, evidence.local), e.func
        if found is not None or not isinstance(f, ast.Attribute):
            return found
        if isinstance(f.value, ast.Name) and names_module(f.value):
            return None
        held = present(evidence.type_of(f.value))
        if held is not None:
            return method_named(self.cx, held, f.attr)
        methods = self.methods.get(f.attr, [])
        places = {span_of(m.node) for m in methods}
        return methods[0] if len(places) == 1 and f.attr not in BUILTIN_NAMES else None

    def arguments(self, func: Func, p: Param) -> Iterator[tuple[Evidence, ast.Call, ast.expr, ParamKind | None]]:
        copies = self.copies.get(span_of(func.node), [func])
        built = {f.owner for f in copies if f.owner is not None and f.node.name == "__init__"}
        for evidence, call in [pair for name in sorted(built or {func.node.name}) for pair in self.calls.get(name, [])]:
            callee = func if func.name in self.through.get(call, ()) else self.callee(evidence, call)
            if callee is None or span_of(callee.node) != span_of(func.node):
                continue
            own = p.name if span_of(evidence.func.node) == span_of(func.node) else ""
            pairs = [(a, spread) for a, to, spread in spread_over(callee, call) if to.name == p.name]
            yield from ((evidence, call, a, p.kind if spread else None) for a, spread in pairs if not named(a, (own,)))

    def passed(self, func: Func, p: Param) -> list[Type | None]:
        self.of(func).start()
        found = [
            self.argument(evidence, a, None)
            for evidence, made in self.made.get(func.name, [])
            for a, to in zip(made.captures, func.params, strict=False)
            if to.name == p.name
        ]
        given = self.arguments(func, p)
        return [
            *found,
            *(None if replaces(o, call, a) else self.argument(o, a, spread) for o, call, a, spread in given),
        ]

    def lent(self, func: Func) -> Iterator[tuple[FnT, int]]:
        for evidence, call in [pair for pairs in self.calls.values() for pair in pairs]:
            for a, t in handed(self.cx, evidence.func, call, evidence.local, guess=True):
                name = a.func if isinstance(a, FunctionValue) else function_named(a, evidence.local)
                if isinstance(t, FnT) and name == func.name:
                    yield t, len(a.captures) if isinstance(a, FunctionValue) else 0

    def argument(self, evidence: Evidence, a: ast.expr, spread: ParamKind | None) -> Type | None:
        if is_none(a):
            return NONE
        t = evidence.type_of(a)
        if t is not None and spread is not None:
            t = each_value(spread, t)
        if t is not None and not isinstance(a, ast.Call | ast.IfExp):
            t = present(t)
        return t if t is not None and (nameable(t) or isinstance(t, FnT)) else None
