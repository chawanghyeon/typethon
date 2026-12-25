import ast
import re

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, Diagnostic, Fix, Span, error_at, replaced, span_of, within
from typethon.middle.contracts import in_signature, nameable, says_little, type_fix
from typethon.middle.program import FnDef, Func, Param
from typethon.middle.types import (
    JSON_CONTAINERS,
    JSON_VALUE,
    JSONV,
    NONE,
    PRIMS,
    STR,
    DictT,
    ListT,
    LitT,
    Type,
    components,
    present,
)
from typethon.syntax.annotation_parts import present_members, unquoted
from typethon.syntax.expressions import leaves, named
from typethon.syntax.scopes import own_parameters
from typethon.syntax.statements import assigned_value
from typethon.syntax.walk import walk
from typethon.typeck.param_uses import type_from_uses
from typethon.typeck.state import FnCtxt
from typethon.validate.function_rules import values_returned

OF_ANY = re.compile(r"\bAny\b")


def bare_name(annotation: ast.expr | None) -> ast.Name | None:
    held = [] if annotation is None else present_members(unquoted(annotation))
    first = held[0] if len(held) == 1 else None
    return first if isinstance(first, ast.Name) and first.id in JSON_CONTAINERS else None


def bare_parameter(cx: FnCtxt, func: Func, p: Param) -> ast.arg | None:
    if JSON_VALUE not in cx.classes or present(p.type) not in JSON_CONTAINERS.values() or func.node.lineno <= 0:
        return None
    arg = next((a for a in own_parameters(func.node.args) if a.arg == p.name), None)
    return None if arg is None or bare_name(arg.annotation) is None else arg


def one_type(found: list[Type | None]) -> Type | None:
    known = {t for t in found if t is not None}
    return known.pop() if len(known) == 1 else JSONV if known else None


def natural_type(cx: FnCtxt, e: ast.expr) -> Type | None:
    if isinstance(e, ast.IfExp):
        return one_type([natural_type(cx, part) for part in leaves(e)])
    if e in cx.widened:
        t = cx.widened[e]
        return PRIMS[t.name] if isinstance(t, LitT) else t
    if isinstance(e, ast.Dict | ast.List) and cx.types.get(e) in JSON_CONTAINERS.values():
        value = one_type([natural_type(cx, part) for part in (e.values if isinstance(e, ast.Dict) else e.elts)])
        return None if value is None else DictT(STR, value) if isinstance(e, ast.Dict) else ListT(value)
    return cx.types.get(e)


def note_bare(cx: FnCtxt, func: Func, params: list[Param], given: list[ast.expr]) -> None:
    for a, p in zip(given, params, strict=False):
        arg = bare_parameter(cx, func, p)
        if arg is not None:
            cx.bare_given.setdefault(span_of(arg), []).append(handed_on(cx, a) or natural_type(cx, a))


def handed_on(cx: FnCtxt, a: ast.expr) -> Span | None:
    func = cx.current()
    p = next((p for p in func.params if named(a, (p.name,)) and cx.bindings.key(a) == p.name), None)
    arg = None if p is None else bare_parameter(cx, func, p)
    return None if arg is None else span_of(arg)


def all_given(cx: FnCtxt, at: Span, asked: set[Span]) -> list[Type | None]:
    asked.add(at)
    found: list[Type | None] = []
    for given in cx.bare_given.get(at, []):
        if not isinstance(given, Span):
            found.append(given)
        elif given not in asked:
            found += all_given(cx, given, asked)
    return found


def told(cx: FnCtxt, found: list[Type | None], name: str) -> Type | None:
    held = [present(t) or t for t in found if t is not None and t != NONE]
    t = one_type([*held])
    known = t is not None and nameable(t) and type(t) is type(JSON_CONTAINERS[name]) and not of_any(t)
    return t if known else None


def of_any(t: Type) -> bool:
    return t == JSONV or any(map(of_any, components(t)))


def result_given(cx: FnCtxt, func: Func, name: str) -> Type | None:
    cx.enter.check_aside(cx, func)
    return told(cx, [natural_type(cx, value) for value in values_returned(func.node)], name)


def called_in(cx: FnCtxt, e: ast.expr) -> Func | None:
    if isinstance(e, ast.Name):
        given = [
            assigned_value(s)
            for s in walk(cx.current().node)
            if isinstance(s, ast.Assign) and named(s.targets[0], (e.id,))
        ]
        return called_in(cx, given[0]) if len(given) == 1 and isinstance(given[0], ast.Call) else None
    target = cx.calls.get(e) if isinstance(e, ast.Call) else None
    return cx.funcs.get(target.name) if isinstance(target, FnDef) else None


def bare_result(cx: FnCtxt, e: ast.expr, wanted: Type) -> Fix | None:
    func = called_in(cx, e)
    written = None if func is None else bare_name(func.node.returns)
    if func is None or written is None:
        return None
    t = result_given(cx, func, written.id)
    if t is None or t != present(wanted):
        return None
    return type_fix(cx.errors, replaced(written, in_signature(cx.errors, func, t)), "the type it returns")


def in_function(d: Diagnostic, func: Func) -> bool:
    whole = span_of(func.node)
    return within(d.span, whole) and d.span.file in (None, whole.file)


def report_bare(cx: FnCtxt) -> None:
    for func in [f for f in cx.funcs.values() if f.node in cx.errors.broken and f.node.lineno > 0]:
        held = [d for d in cx.errors.found if in_function(d, func) and OF_ANY.search(d.message)]
        for p in func.params if held else []:
            arg = bare_parameter(cx, func, p)
            written = None if arg is None else bare_name(arg.annotation)
            if arg is None or written is None:
                continue
            given = all_given(cx, span_of(arg), set()) or [type_from_uses(cx, func, p.name)]
            t = told(cx, given, written.id)
            if t is not None:
                cx.errors.found = [d for d in cx.errors.found if d not in held]
                cx.errors.record(bare_error(cx, func, arg, written, t))


def bare_error(cx: FnCtxt, func: Func, arg: ast.arg, written: ast.Name, t: Type) -> CompileError:
    fix = type_fix(cx.errors, replaced(written, in_signature(cx.errors, func, t)), "the type its calls pass")
    message = f"parameter `{arg.arg}` {says_little(written)}, so its items are `Any`"
    return error_at(written, Code.MISSING_ANNOTATION, message, fix)
