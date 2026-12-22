import ast

from typethon.astutil import called_name, every_arg
from typethon.codes import Code
from typethon.context import CheckContext
from typethon.errors import CHANGING_COPY, CompileError, error_at, help_only
from typethon.modes import Modes
from typethon.program import Func, Param
from typethon.types import NONE, PRIMS, BoxFnT, ClosureT, FnT, LitT, Mode, Prim, Type, holds_loans, show

PENDING = Prim("the type its calls pass")


def argument_type(modes: Modes, func: str, arg: str) -> Type:
    return modes.arguments.get((func, arg), PENDING)


def calls_by_name(funcs: list[Func]) -> list[tuple[str, str]]:
    return [(f.name, name) for f in funcs for n in ast.walk(f.node) if (name := called_name(n)) is not None]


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
        if t == NONE or holds_loans(t) or isinstance(t, FnT | ClosureT | BoxFnT):
            raise error_at(
                a,
                Code.MISSING_ANNOTATION,
                f"parameter `{p.name}` of `{callee.node.name}` needs a type annotation: "
                f"this call passes {show(t)}, which does not name a type to give it",
                help_only(f"write the type of `{p.name}` after its name"),
            )
        return t

    def report_pending(self) -> None:
        if self.module.modes.size != self.known_modes:
            return
        funcs = list(self.funcs.values())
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
