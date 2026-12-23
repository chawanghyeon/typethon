import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CHANGING_COPY, CompileError, error_at, help_only
from typethon.middle.modes import Modes
from typethon.middle.program import INIT, Func, Param, ParamKind
from typethon.middle.types import (
    NONE,
    PRIMS,
    BoxFnT,
    ClosureT,
    FnT,
    LitT,
    Mode,
    Prim,
    RefinedT,
    Type,
    holds_loans,
    show,
)
from typethon.syntax.astutil import called_name, every_arg, free_name
from typethon.syntax.scopes import bound_names
from typethon.syntax.walk import walk
from typethon.typeck.context import CheckContext

PENDING = Prim("the type its calls pass")


def argument_type(modes: Modes, func: str, arg: str) -> Type:
    return modes.arguments.get((func, arg), PENDING)


def unnameable(t: Type) -> bool:
    return t == NONE or holds_loans(t) or isinstance(t, FnT | ClosureT | BoxFnT)


def calls_by_name(funcs: list[Func]) -> list[tuple[str, str]]:
    return [(f.name, name) for f in funcs for n in walk(f.node) if (name := called_name(n)) is not None]


class ParamInference(CheckContext):
    def unresolved(self, func: Func) -> bool:
        return any(p.type == PENDING for p in func.params)

    def from_calls(self, callee: Func, params: list[Param], what: str) -> str:
        taken = self.module.modes.arguments
        learned = any((callee.name, p.name) in taken for p in params)
        return f"{what}, whose parameter types come from its calls," if learned else what

    def learn_arguments(self, callee: Func, params: list[Param], given: list[ast.expr]) -> None:
        asked = [(a, p) for a, p in zip(given, params, strict=False) if p.type == PENDING]
        for a, p in asked:
            got = self.expr(a, None, Mode.READ)
            self.module.modes.arguments.setdefault((callee.name, p.name), self.passable(a, p, callee, got))
        if asked:
            raise CompileError()

    def passable(self, a: ast.expr, p: Param, callee: Func, got: Type) -> Type:
        t = PRIMS[got.name] if isinstance(got, LitT) else got
        if unnameable(t):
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
        return not (t == PENDING or isinstance(t, RefinedT) or unnameable(t))

    def learn_from_uses(self, func: Func) -> bool:
        local = bound_names(func.node)
        calls = [n for n in walk(func.node) if isinstance(n, ast.Call)]
        learned = False
        for p in [p for p in func.params if p.type == PENDING]:
            found = [t for e in calls for t in self.declared_types(e, p.name, local - {p.name})]
            if found and all(t == found[0] for t in found):
                self.module.modes.arguments.setdefault((func.name, p.name), found[0])
                learned = True
        return learned

    def report_pending(self) -> None:
        if self.module.modes.size != self.known_modes:
            return
        funcs = list(self.funcs.values())
        if any([self.learn_from_uses(f) for f in funcs if self.unresolved(f)]):
            return
        calls = calls_by_name(funcs)
        for func in [f for f in funcs if self.unresolved(f) and CHANGING_COPY not in f.name]:
            if any(callee == func.node.name and caller != func.name for caller, callee in calls):
                continue
            twin = self.funcs.get(f"{func.name}{CHANGING_COPY}")
            if twin is not None and not self.unresolved(twin):
                continue
            pending = {p.name for p in func.params if p.type == PENDING}
            for arg in [a for a in every_arg(func.node) if a.arg in pending]:
                with self.errors.within(func.node):
                    raise error_at(arg, Code.MISSING_ANNOTATION, f"parameter `{arg.arg}` needs a type annotation")
