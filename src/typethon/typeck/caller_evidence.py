import ast

from typethon.diagnostics.errors import Span, span_of
from typethon.middle.contracts import nameable
from typethon.middle.program import Func, Param, ParamKind
from typethon.middle.types import NONE, FnT, Type, present
from typethon.syntax.calls import before_star
from typethon.syntax.expressions import is_none, named
from typethon.syntax.scopes import names_module
from typethon.typeck.lineage import method_named
from typethon.typeck.param_evidence import BUILTIN_NAMES, Evidence
from typethon.typeck.param_uses import callee_of, each_value, paired
from typethon.typeck.state import FnCtxt

Given = list[tuple[ast.expr, Param, bool]]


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


class Callers:
    def __init__(self, cx: FnCtxt) -> None:
        self.cx = cx
        self.shared: dict[str, Evidence] = {}
        self.calls: dict[str, list[tuple[Evidence, ast.Call]]] = {}
        self.copies: dict[Span, list[Func]] = {}
        self.methods: dict[str, list[Func]] = {}
        for func in cx.funcs.values():
            self.copies.setdefault(span_of(func.node), []).append(func)
            if func.owner is not None:
                self.methods.setdefault(func.node.name, []).append(func)
        for func in [f for f in cx.funcs.values() if f.node.lineno >= 0]:
            evidence = Evidence(cx, func, self.shared)
            for call in evidence.calls:
                f = call.func
                name = f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else ""
                self.calls.setdefault(name, []).append((evidence, call))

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

    def passed(self, func: Func, p: Param) -> list[Type | None]:
        copies = self.copies.get(span_of(func.node), [func])
        built = {f.owner for f in copies if f.owner is not None and f.node.name == "__init__"}
        found: list[Type | None] = []
        self.of(func).start()
        for evidence, call in [pair for name in sorted(built or {func.node.name}) for pair in self.calls.get(name, [])]:
            callee = self.callee(evidence, call)
            if callee is None or span_of(callee.node) != span_of(func.node):
                continue
            own = p.name if span_of(evidence.func.node) == span_of(func.node) else ""
            pairs = [(a, spread) for a, to, spread in spread_over(callee, call) if to.name == p.name]
            given = [(a, spread) for a, spread in pairs if not named(a, (own,))]
            found += [self.argument(evidence, a, p.kind if spread else None) for a, spread in given]
        return found

    def argument(self, evidence: Evidence, a: ast.expr, spread: ParamKind | None) -> Type | None:
        if is_none(a):
            return NONE
        t = evidence.type_of(a)
        if t is not None and spread is not None:
            t = each_value(spread, t)
        if t is not None and not isinstance(a, ast.Call):
            t = present(t)
        return t if t is not None and (nameable(t) or isinstance(t, FnT)) else None
