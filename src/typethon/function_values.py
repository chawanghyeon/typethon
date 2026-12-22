import ast

from typethon.astutil import placed, source_text
from typethon.codes import Code
from typethon.collect import (
    Collector,
)
from typethon.errors import CompileError, error_at, help_only
from typethon.program import (
    CallTarget,
    Func,
    FunctionValue,
    Intrinsic,
    NestedDef,
    Param,
    ParamKind,
    RefMode,
    shown_name,
)
from typethon.types import INFERRED, NONE, ClosureT, DynT, FnT, IterT, Mode, OptT, Type, UnionT, show

PASSED = "pass it to a `Callable[...]` parameter, or call it"


class FunctionValues(Collector):
    calls: dict[ast.Call, CallTarget]
    arguments: dict[ast.Call, list[ast.expr]]
    views: dict[ast.expr, OptT | DynT | UnionT | FnT]
    partial: dict[str, tuple[ast.Name, ast.expr]]

    def captured_type(self, name: ast.expr, inner: str) -> Type:
        assert isinstance(name, ast.Name)
        var = self.variable(name)[1]
        if var is None or self.bindings.key(name) in self.partial:
            raise error_at(
                name,
                Code.UNBOUND_VARIABLE,
                f"`{shown_name(inner)}` uses `{name.id}`, which has no value yet here",
                help_only(f"assign `{name.id}` before calling or passing `{shown_name(inner)}`"),
            )
        if isinstance(var.type, IterT):
            raise error_at(name, Code.PINNED_ITERATOR, f"`{shown_name(inner)}` cannot use the iterator `{name.id}`")
        return var.type

    def stmt_NestedDef(self, s: NestedDef) -> None:
        made = s.value
        names = [n for n in made.captures if isinstance(n, ast.Name)]
        if all(self.variable(n)[1] is not None and self.bindings.key(n) not in self.partial for n in names):
            self.defined(made.func, made.captures)

    def defined(self, name: str, captures: list[ast.expr]) -> Func:
        func = self.funcs.get(name)
        if func is None:
            captured = tuple(self.captured_type(n, name) for n in captures)
            func = self.signature(self.lifted[name].node, None, captured)
        return func

    def lambda_function(self, e: FunctionValue, expected: Type | None) -> Func:
        if not isinstance(expected, FnT):
            raise error_at(
                e,
                Code.LENT_FUNCTION,
                "a lambda is only passed to a `Callable[...]` parameter or given as the `key` of sorted, list.sort, "
                "min and max",
                help_only("define it with `def` to call it by name"),
            )
        node = self.lifted[e.func].node
        a = node.args
        own = a.args[len(e.captures) :]
        if len(own) != len(expected.params) or a.defaults or a.kwonlyargs or a.vararg or a.kwarg:
            raise error_at(e, Code.INVALID_ARGUMENT_TYPE, f"this lambda must take {len(expected.params)} parameter(s)")
        if expected.ret == NONE and isinstance(node.body[0], ast.Return) and node.body[0].value is not None:
            node.body = [placed(ast.Expr(node.body[0].value), node.body[0])]
        func = Func(e.func, [], expected.ret, node)
        captured = [self.captured_type(n, e.func) for n in e.captures]
        for i, (arg, t) in enumerate(zip(a.args, [*captured, *expected.params], strict=True)):
            self.add_param(func, arg, Param(arg.arg, t, Mode.READ, captured=i < len(captured)))
        self.funcs[e.func] = func
        return func

    def lambda_return(self, e: FunctionValue, params: tuple[Type, ...]) -> Type:
        func = self.lambda_function(e, FnT(params, INFERRED))
        self.check_aside(func)
        if func.ret == INFERRED:
            raise CompileError()
        return func.ret

    def infer_FunctionValue(self, e: FunctionValue, expected: Type | None, use: Mode) -> Type:
        lifted = self.lifted.get(e.func)
        if lifted is not None and lifted.lam:
            func = self.funcs.get(e.func) or self.lambda_function(e, expected)
        else:
            func = self.defined(e.func, e.captures) if lifted is not None else self.funcs[e.func]
        if not isinstance(expected, FnT):
            raise error_at(e, Code.LENT_FUNCTION, f"the function `{e.text}` is not a value here", help_only(PASSED))
        if func.lends is not RefMode.NEVER:
            self.module.modes.refuse(func.name)
            raise CompileError()
        for name, p in zip(e.captures, func.params, strict=False):
            self.expr(name, p.type, p.mode)
        return ClosureT(func.name, self.function_type(e, func, func.params[len(e.captures) :]))

    def function_type(self, e: FunctionValue, func: Func, params: list[Param]) -> FnT:
        self.settled(func, e)
        for p in params:
            if p.kind is not ParamKind.POSITIONAL or p.mode is not Mode.READ:
                shape = f"`{p.mode.value}`" if p.mode is not Mode.READ else "keyword-only"
                raise error_at(
                    e,
                    Code.LENT_FUNCTION,
                    f"`{e.text}` cannot be passed as a function value: its parameter `{p.name}` is {shape}",
                    help_only("a `Callable[...]` passes each argument by position and lends it read-only"),
                )
        if func.generator or func.coroutine or func.receiver:
            what = "a generator" if func.generator else "a coroutine" if func.coroutine else "a method"
            raise error_at(e, Code.LENT_FUNCTION, f"`{e.text}` is {what}, which cannot be passed as a function value")
        return FnT(tuple(p.type for p in params), func.ret)

    def lent_function(self, e: ast.expr, t: ClosureT, expected: FnT) -> FnT:
        if t.sig != expected:
            raise error_at(
                e,
                Code.INVALID_ARGUMENT_TYPE,
                f"`{source_text(e)}` is {show(t)}, but this parameter takes {show(expected)}",
            )
        self.views[e] = expected
        return expected

    def local_call(self, e: ast.Call, name: str) -> Type | None:
        if name in self.lifted:
            func = self.defined(name, e.args[: self.lifted[name].captures])
            return self.invoke(e, func, func.params, f"`{shown_name(name)}`")
        var = self.current().vars.get(name)
        return self.call_value(e, var.type) if var is not None and isinstance(var.type, FnT) else None

    def call_value(self, e: ast.Call, t: FnT) -> Type:
        assert isinstance(e.func, ast.Name)
        if e.keywords:
            raise error_at(e, Code.INVALID_ARGUMENTS, f"`{e.func.id}` takes its arguments by position")
        self.args(e, [(p, Mode.READ) for p in t.params], f"`{e.func.id}`")
        self.expr(e.func, t, Mode.READ)
        self.arguments[e] = [e.func, *e.args]
        self.calls[e] = Intrinsic.CALL
        return t.ret

    def unlent(self, e: ast.Name, t: Type, expected: Type | None) -> None:
        if isinstance(t, FnT) and not isinstance(expected, FnT):
            raise error_at(e, Code.LENT_FUNCTION, f"the function `{e.id}` is not a value here", help_only(PASSED))
