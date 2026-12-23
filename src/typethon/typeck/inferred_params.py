import ast
from collections.abc import Iterator
from contextlib import suppress
from dataclasses import replace

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    CHANGING_COPY,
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
from typethon.middle.types import (
    NONE,
    PRIMS,
    CoroT,
    LitT,
    Mode,
    OptT,
    Prim,
    RefinedT,
    Type,
    show,
)
from typethon.syntax.astutil import every_arg, free_name, is_none
from typethon.syntax.scopes import bound_names
from typethon.syntax.walk import children, walk
from typethon.typeck.context import CheckContext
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
PENDING = Prim("the type its calls pass")


def header_calls(node: ast.AST) -> Iterator[ast.Call]:
    for child in children(node):
        if isinstance(child, ast.Call):
            yield child
        if not isinstance(child, INNER):
            yield from header_calls(child)


def written_here(name: str) -> bool:
    return CHANGING_COPY not in name and not name.startswith("$")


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


class ParamInference(CheckContext):
    def unresolved(self, func: Func) -> bool:
        return any(p.type == PENDING for p in func.params)

    def unbuilt(self, name: str) -> bool:
        init = self.funcs.get(f"{name}.__init__")
        return init is not None and self.unresolved(init)

    def learn_arguments(self, callee: Func, params: list[Param], given: list[ast.expr]) -> None:
        asked = [(a, p) for a, p in zip(given, params, strict=False) if p.type == PENDING]
        for a, p in asked:
            got = NONE if is_none(a) else self.passable(a, p, callee, self.expr(a, None, Mode.READ))
            where = next(span_of(arg) for arg in every_arg(callee.node) if arg.arg == p.name)
            self.passed_types.setdefault(where, []).append(got)
        if asked:
            raise CompileError()

    def learn_later_calls(self, s: ast.stmt) -> None:
        names = {part for f in self.funcs.values() if self.unresolved(f) for part in (f.node.name, f.owner)}
        for call in header_calls(s) if names else []:
            f = call.func
            if (f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else None) in names:
                with suppress(CompileError):
                    self.expr(call, None, Mode.READ)

    def passable(self, a: ast.expr, p: Param, callee: Func, got: Type) -> Type:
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

    def callee_of(self, e: ast.Call, local: set[str]) -> Func | None:
        f = e.func
        if free_name(f, local):
            return self.funcs.get(f.id)
        if isinstance(f, ast.Attribute) and free_name(f.value, local):
            return self.module_method(f.value.id, f.attr)
        return None

    def module_method(self, name: str, method: str) -> Func | None:
        init = self.funcs.get(INIT)
        var = init.vars.get(name) if init is not None and name in self.module.values else None
        return None if var is None else self.method_of(var.type, method)

    def declared_types(self, e: ast.Call, name: str, local: set[str]) -> list[Type]:
        callee = self.callee_of(e, local)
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
            if isinstance(a, ast.Name) and a.id == name and self.bindings.key(a) == name and self.usable(p.type)
        ]

    def usable(self, t: Type) -> bool:
        return not (t == PENDING or isinstance(t, RefinedT) or not nameable(t))

    def type_from_uses(self, func: Func, name: str) -> Type | None:
        local = bound_names(func.node) - {name}
        calls = [n for n in walk(func.node) if isinstance(n, ast.Call)]
        found = [t for e in calls for t in self.declared_types(e, name, local)]
        return found[0] if found and all(t == found[0] for t in found) else None

    def report_pending(self) -> None:
        for func in [f for f in self.funcs.values() if self.unresolved(f) and CHANGING_COPY not in f.name]:
            pending = {p.name for p in func.params if p.type == PENDING}
            for arg in [a for a in every_arg(func.node) if a.arg in pending]:
                message = f"parameter `{arg.arg}` needs a type annotation"
                with self.errors.within(func.node):
                    raise error_at(arg, Code.MISSING_ANNOTATION, message, self.param_fix(func, arg))

    def settle_result(self, func: Func) -> None:
        if self.choices.result is not None:
            func.ret = self.returning(func, self.choices.result)

    def left_out_result(self, func: Func) -> Type | None:
        if gives_none(func.node):
            return NONE
        known = func.name in self.checked and func.node not in self.errors.broken and not func.unsettled
        if func.node.returns is not None or func.lam or not known:
            return None
        return func.ret.result if isinstance(func.ret, CoroT) else func.ret

    def report_results(self) -> None:
        for func in [f for f in self.funcs.values() if f.node.lineno > 0 and written_here(f.name)]:
            t = self.left_out_result(func)
            if t is not None:
                text = self.in_signature(func, t)
                fix = type_fix(self.errors, written_result(func.node, text), "the type it returns")
                message = f"function `{shown_name(func.name)}` needs a return annotation"
                with self.errors.within():
                    raise error_at(func.node, Code.MISSING_ANNOTATION, message, fix)

    def written_class(self, name: str) -> bool:
        made = self.instances.get(name)
        return name in self.classes and (made is None or all(map(self.generic_in, made.args)))

    def untyped_fields(self) -> dict[Span, tuple[Class, str, Untyped]]:
        owners = [(self.classes[c], untyped) for c, untyped in self.lowered.untyped.items() if self.written_class(c)]
        found = [(owner, name, first) for owner, untyped in owners for name, first in untyped.items()]
        return {span_of(f.at): (c, n, f) for c, n, f in found if n in c.fields and not inside_library(f.at)}

    def report_fields(self) -> None:
        for owner, name, first in self.untyped_fields().values():
            with self.errors.within():
                message = f"field `self.{name}` needs a type annotation"
                raise error_at(first.at, Code.MISSING_ANNOTATION, message, self.field_fix(owner, name, first))

    def field_fix(self, owner: Class, name: str, first: Untyped) -> Fix:
        t = owner.fields[name]
        text = self.errors.show(show(PRIMS[t.name] if isinstance(t, LitT) else t))
        if first.alone:
            return type_fix(self.errors, written_after(first.at, f": {text}"), "the type it holds")
        start = body_start(owner.node)
        edit = Edit(start, f"{name}: {text}\n{' ' * start.col}")
        return type_fix(self.errors, edit, "the type it holds in the class body")

    def in_signature(self, func: Func, t: Type) -> str:
        text = self.errors.show(show(t))
        return text if func.owner is None else text.replace(f"{self.errors.show(func.owner)}.", "")

    def param_fix(self, func: Func, arg: ast.arg) -> Fix | None:
        passed = [*self.passed_types.get(span_of(arg), []), *default_types(func, arg.arg)]
        held = list(dict.fromkeys(t for t in passed if t != NONE))
        if len(held) > 1:
            shown = " and ".join(f"`{self.errors.show(show(t))}`" for t in held)
            return help_only(f"its calls pass {shown}; write the type that takes both")
        t = held[0] if held else self.type_from_uses(func, arg.arg)
        if t is None:
            return None
        text = self.in_signature(func, OptT(t) if NONE in passed and not isinstance(t, OptT) else t)
        return type_fix(self.errors, param_edit(func, arg, text), "the type its calls pass")
