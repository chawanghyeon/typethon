import ast
from collections.abc import Iterator
from contextlib import suppress
from dataclasses import replace

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    CompileError,
    Edit,
    Fix,
    Span,
    error_at,
    help_only,
    inside_library,
    span_of,
    written_after,
    written_result,
)
from typethon.lowering.lower import Untyped
from typethon.middle.contracts import nameable, type_fix
from typethon.middle.program import INIT, Class, Func, Param, ParamKind, shown_name
from typethon.middle.types import NONE, PRIMS, CoroT, LitT, Mode, OptT, RefinedT, Type, show
from typethon.syntax.astutil import every_arg, free_name, is_none
from typethon.syntax.scopes import bound_names
from typethon.syntax.walk import children, walk
from typethon.typeck.lineage import PENDING, generic_in, method_named, unresolved
from typethon.typeck.never_returns import returning
from typethon.typeck.state import FnCtxt
from typethon.validate.function_rules import gives_none

INNER = (
    ast.stmt,
    ast.excepthandler,
    ast.match_case,
    ast.Lambda,
    ast.ListComp,
    ast.SetComp,
    ast.DictComp,
    ast.GeneratorExp,
)


def header_calls(node: ast.AST) -> Iterator[ast.Call]:
    for child in children(node):
        if isinstance(child, ast.Call):
            yield child
        if not isinstance(child, INNER):
            yield from header_calls(child)


def written_here(name: str) -> bool:
    return not name.startswith("$")


def param_edit(func: Func, arg: ast.arg, text: str) -> Edit:
    after = written_after(arg, f": {text}")
    default = next((p.default for p in func.params if p.name == arg.arg), None)
    if default is None or (default.lineno, default.col_offset) != (after.span.line, after.span.col + 1):
        return after
    return Edit(replace(after.span, end_col=after.span.col + 1), f": {text} = ")


def body_start(cls: ast.ClassDef) -> Span:
    held = [first for s in cls.body for first in [*getattr(s, "decorator_list", []), s]]
    own = [n for n in held if cls.lineno < n.lineno <= (cls.end_lineno or cls.lineno)]
    first = min(own, key=lambda n: (n.lineno, isinstance(n, ast.expr)))
    line, col = first.lineno, min(n.col_offset for n in own if isinstance(n, ast.stmt))
    return Span(line, col, line, col, span_of(first).file)


def default_types(func: Func, name: str) -> list[Type]:
    value = next((p.default for p in func.params if p.name == name), None)
    if not isinstance(value, ast.Constant):
        return []
    return [NONE if value.value is None else PRIMS[type(value.value).__name__]]


def learn_arguments(cx: FnCtxt, callee: Func, params: list[Param], given: list[ast.expr]) -> None:
    asked = [(a, p) for a, p in zip(given, params, strict=False) if p.type == PENDING]
    for a, p in asked:
        got = NONE if is_none(a) else passable(a, p, callee, cx.enter.expr(cx, a, None, Mode.READ))
        where = next(span_of(arg) for arg in every_arg(callee.node) if arg.arg == p.name)
        cx.passed_types.setdefault(where, []).append(got)
    if asked:
        raise CompileError()


def learn_later_calls(cx: FnCtxt, s: ast.stmt) -> None:
    names = {part for f in cx.funcs.values() if unresolved(f) for part in (f.node.name, f.owner)}
    for call in header_calls(s) if names else []:
        f = call.func
        if (f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else None) in names:
            with suppress(CompileError):
                cx.enter.expr(cx, call, None, Mode.READ)


def passable(a: ast.expr, p: Param, callee: Func, got: Type) -> Type:
    t = PRIMS[got.name] if isinstance(got, LitT) else got
    if not nameable(t):
        raise error_at(
            a,
            Code.MISSING_ANNOTATION,
            f"parameter `{p.name}` of `{callee.node.name}` needs a type annotation: "
            f"this call passes {show(t)}, which does not name a type to give it",
            help_only(f"write the type of `{p.name}` after its name"),
        )
    return t


def callee_of(cx: FnCtxt, e: ast.Call, local: set[str]) -> Func | None:
    f = e.func
    if free_name(f, local):
        return cx.funcs.get(f.id)
    if isinstance(f, ast.Attribute) and free_name(f.value, local):
        return module_method(cx, f.value.id, f.attr)
    return None


def module_method(cx: FnCtxt, name: str, method: str) -> Func | None:
    init = cx.funcs.get(INIT)
    var = init.vars.get(name) if init is not None and name in cx.module.values else None
    return None if var is None else method_named(cx, var.type, method)


def declared_types(cx: FnCtxt, e: ast.Call, name: str, local: set[str]) -> list[Type]:
    callee = callee_of(cx, e, local)
    if callee is None or callee.patterns or callee.template is not None:
        return []
    if any(isinstance(a, ast.Starred) for a in e.args):
        return []
    params = callee.params[1:] if callee.receiver else callee.params
    by_position = [p for p in params if p.kind is ParamKind.POSITIONAL]
    by_name = {p.name: p for p in params if p.kind in (ParamKind.POSITIONAL, ParamKind.KEYWORD)}
    given = [*zip(e.args, by_position, strict=False)]
    given += [(kw.value, by_name[kw.arg]) for kw in e.keywords if kw.arg in by_name]
    return [
        p.type
        for a, p in given
        if isinstance(a, ast.Name) and a.id == name and cx.bindings.key(a) == name and usable(p.type)
    ]


def usable(t: Type) -> bool:
    return not (t == PENDING or isinstance(t, RefinedT) or not nameable(t))


def type_from_uses(cx: FnCtxt, func: Func, name: str) -> Type | None:
    local = bound_names(func.node) - {name}
    calls = [n for n in walk(func.node) if isinstance(n, ast.Call)]
    found = [t for e in calls for t in declared_types(cx, e, name, local)]
    return found[0] if found and all(t == found[0] for t in found) else None


def report_pending(cx: FnCtxt) -> None:
    for func in [f for f in cx.funcs.values() if unresolved(f)]:
        pending = {p.name for p in func.params if p.type == PENDING}
        for arg in [a for a in every_arg(func.node) if a.arg in pending]:
            message = f"parameter `{arg.arg}` needs a type annotation"
            with cx.errors.within(func.node):
                raise error_at(arg, Code.MISSING_ANNOTATION, message, param_fix(cx, func, arg))


def settle_result(cx: FnCtxt, func: Func) -> None:
    if cx.choices.result is not None:
        func.ret = returning(func, cx.choices.result)


def left_out_result(cx: FnCtxt, func: Func) -> Type | None:
    if gives_none(func.node):
        return NONE
    known = func.name in cx.checked and func.node not in cx.errors.broken and not func.unsettled
    if func.node.returns is not None or func.lam or not known:
        return None
    return func.ret.result if isinstance(func.ret, CoroT) else func.ret


def report_results(cx: FnCtxt) -> None:
    for func in [f for f in cx.funcs.values() if f.node.lineno > 0 and written_here(f.name)]:
        t = left_out_result(cx, func)
        if t is not None:
            text = in_signature(cx, func, t)
            fix = type_fix(cx.errors, written_result(func.node, text), "the type it returns")
            message = f"function `{shown_name(func.name)}` needs a return annotation"
            with cx.errors.within():
                raise error_at(func.node, Code.MISSING_ANNOTATION, message, fix)


def written_class(cx: FnCtxt, name: str) -> bool:
    made = cx.instances.get(name)
    return name in cx.classes and (made is None or all(generic_in(cx, t) for t in made.args))


def untyped_fields(cx: FnCtxt) -> dict[Span, tuple[Class, str, Untyped]]:
    owners = [(cx.classes[c], untyped) for c, untyped in cx.lowered.untyped.items() if written_class(cx, c)]
    found = [(owner, name, first) for owner, untyped in owners for name, first in untyped.items()]
    return {span_of(f.at): (c, n, f) for c, n, f in found if n in c.fields and not inside_library(f.at)}


def report_fields(cx: FnCtxt) -> None:
    for owner, name, first in untyped_fields(cx).values():
        with cx.errors.within():
            message = f"field `self.{name}` needs a type annotation"
            raise error_at(first.at, Code.MISSING_ANNOTATION, message, field_fix(cx, owner, name, first))


def field_fix(cx: FnCtxt, owner: Class, name: str, first: Untyped) -> Fix:
    t = owner.fields[name]
    text = cx.errors.show(show(PRIMS[t.name] if isinstance(t, LitT) else t))
    if first.alone:
        return type_fix(cx.errors, written_after(first.at, f": {text}"), "the type it holds")
    start = body_start(owner.node)
    edit = Edit(start, f"{name}: {text}\n{' ' * start.col}")
    return type_fix(cx.errors, edit, "the type it holds in the class body")


def in_signature(cx: FnCtxt, func: Func, t: Type) -> str:
    text = cx.errors.show(show(t))
    return text if func.owner is None else text.replace(f"{cx.errors.show(func.owner)}.", "")


def param_fix(cx: FnCtxt, func: Func, arg: ast.arg) -> Fix | None:
    passed = [*cx.passed_types.get(span_of(arg), []), *default_types(func, arg.arg)]
    held = list(dict.fromkeys(t for t in passed if t != NONE))
    if len(held) > 1:
        shown = " and ".join(f"`{cx.errors.show(show(t))}`" for t in held)
        return help_only(f"its calls pass {shown}; write the type that takes both")
    t = held[0] if held else type_from_uses(cx, func, arg.arg)
    if t is None:
        return None
    text = in_signature(cx, func, OptT(t) if NONE in passed and not isinstance(t, OptT) else t)
    return type_fix(cx.errors, param_edit(func, arg, text), "the type its calls pass")
