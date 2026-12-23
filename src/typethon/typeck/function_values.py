import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, error_at, help_only
from typethon.middle.contracts import KEEPS, contract_fix
from typethon.middle.program import (
    CallTarget,
    Func,
    FunctionValue,
    Intrinsic,
    NestedDef,
    Param,
    ParamKind,
    shown_name,
)
from typethon.middle.types import (
    INFERRED,
    NONE,
    BoxFnT,
    ClassT,
    ClosureT,
    DynT,
    FnT,
    IterT,
    Mode,
    OptT,
    Type,
    UnionT,
    may_return,
    present,
    show,
)
from typethon.syntax.astutil import placed, source_text
from typethon.typeck.collect import (
    Collector,
)

PASSED = "store it where a `Callable[...]` is expected, pass it to a `Callable[...]` parameter, or call it"
COPY_RESULT = "pass a function that returns `copy.deepcopy` of it"
LENT_STORED = "`{name}` is a function lent to this call; a function that is stored, returned or captured is owned"


def signature_of(t: Type | None) -> FnT | None:
    t = present(t)
    return t.sig if isinstance(t, BoxFnT) else t if isinstance(t, FnT) else None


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
            self.check_aside(func)
        return func

    def lambda_function(self, e: FunctionValue, expected: Type | None) -> Func:
        expected = signature_of(expected)
        if expected is None:
            raise error_at(
                e,
                Code.LENT_FUNCTION,
                "a lambda takes its parameter types from the `Callable[...]` it is assigned to or passed to, or from "
                "the `key` of sorted, list.sort, min and max",
                help_only("annotate the variable or field `Callable[...]`, or define the function with `def`"),
            )
        node = self.lifted[e.func].node
        a = node.args
        own = a.args[len(e.captures) :]
        if len(own) != len(expected.params) or a.defaults or a.kwonlyargs or a.vararg or a.kwarg:
            raise error_at(e, Code.INVALID_ARGUMENT_TYPE, f"this lambda must take {len(expected.params)} parameter(s)")
        if expected.ret == NONE and isinstance(node.body[0], ast.Return) and node.body[0].value is not None:
            node.body = [placed(ast.Expr(node.body[0].value), node.body[0])]
        func = Func(e.func, [], expected.ret, node, lam=True)
        captured = [self.captured_type(n, e.func) for n in e.captures]
        for i, (arg, t) in enumerate(zip(a.args, [*captured, *expected.params], strict=True)):
            mode = self.captured_mode(func, arg.arg) if i < len(captured) else Mode.READ
            self.add_param(func, arg, Param(arg.arg, t, mode, captured=i < len(captured)))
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
        lam = lifted is not None and lifted.lam
        if lam:
            func = self.funcs.get(e.func) or self.lambda_function(e, expected)
            self.check_aside(func)
        else:
            func = self.defined(e.func, e.captures) if lifted is not None else self.funcs[e.func]
        owned = isinstance(present(expected), BoxFnT) or (expected is None and not lam)
        if not owned and not isinstance(expected, FnT):
            raise error_at(e, Code.LENT_FUNCTION, f"the function `{e.text}` is not a value here", help_only(PASSED))
        if func.lends:
            if self.module.modes.refuse(func):
                raise CompileError()
            message = f"the function `{e.text}` lends its result as `borrow[...]`, which a `Callable[...]` does not say"
            raise error_at(e, Code.LENT_FUNCTION, message, help_only(COPY_RESULT))
        if func.viewing:
            raise error_at(
                e,
                Code.LENT_FUNCTION,
                f"`{e.text}` returns items it borrows, which a function value cannot hand on",
                help_only("call it where its items are read, or return a list of `copy.deepcopy` of each item"),
            )
        for name, p in zip(e.captures, func.params, strict=False):
            if owned:
                self.owned_capture(e, name, p)
            else:
                self.expr(name, p.type, p.mode)
        sig = self.function_type(e, func, func.params[len(e.captures) :])
        return BoxFnT(may_return(sig)) if owned else ClosureT(func.name, sig)

    def owned_capture(self, e: FunctionValue, name: ast.expr, p: Param) -> None:
        assert isinstance(name, ast.Name)
        if name.id in e.shared and p.mode is Mode.INOUT:
            raise error_at(
                name,
                Code.SHARED_REFERENCE,
                f"`{e.text}` changes `{name.id}`, and CPython's function would share that variable with the code "
                f"around it, while `{e.text}` keeps a value of its own",
                help_only(
                    f"use `{name.id}` only before `{e.text}` is made, and make `{e.text}` once outside any loop, "
                    f"or call `{e.text}` only where it is written"
                ),
            )
        if name.id in e.unstable and name.id in e.shared:
            raise error_at(
                name,
                Code.SHARED_REFERENCE,
                f"`{name.id}` is assigned again, in a loop or by another function, and CPython's function would read "
                f"its latest value, while `{e.text}` keeps the value `{name.id}` has when it is made",
                help_only("make the function in a helper that takes the value as a parameter"),
            )
        if isinstance(p.type, FnT):
            self.owned_function(name)
        self.expr(name, p.type, Mode.OWN)

    def owned_function(self, e: ast.expr) -> None:
        func = self.current()
        param = next((p for p in func.params if isinstance(e, ast.Name) and p.name == e.id and not p.captured), None)
        if param is None or param.name in func.patterns:
            raise error_at(
                e,
                Code.LENT_FUNCTION,
                LENT_STORED.format(name=source_text(e)),
                help_only("take it as `own[Callable[...]]` or call it where it is lent"),
            )
        message = KEEPS.format(name=param.name)
        raise error_at(e, Code.READONLY_PARAMETER, message, contract_fix(self, func.name, param, Mode.OWN))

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

    def lent_function(self, e: ast.expr, t: ClosureT | BoxFnT, expected: FnT) -> FnT:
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
        assert isinstance(e.func, ast.Name)
        var = self.visible(e.func)
        t = None if var is None else self.narrowed_type(e.func, var.type)
        return self.call_value(e, t) if isinstance(t, FnT | BoxFnT) else None

    def call_value(self, e: ast.Call, t: FnT | BoxFnT, typed: bool = False) -> Type:
        sig = t.sig if isinstance(t, BoxFnT) else t
        what = f"`{source_text(e.func)}`"
        if e.keywords:
            raise error_at(e, Code.INVALID_ARGUMENTS, f"{what} takes its arguments by position")
        self.read_all(e, sig.params, what)
        if not typed:
            self.expr(e.func, t, Mode.READ)
        self.arguments[e] = [e.func, *e.args]
        self.calls[e] = Intrinsic.CALL
        return sig.ret

    def call_expression(self, e: ast.Call) -> Type:
        t = self.expr(e.func, None, Mode.READ)
        if not isinstance(t, BoxFnT):
            raise error_at(e, Code.INVALID_CALL, f"`{source_text(e.func)}` is {show(t)}, which is not a function")
        return self.call_value(e, t, True)

    def stored_function(self, recv: Type, attr: str) -> bool:
        if not isinstance(recv, ClassT | DynT) or recv.name not in self.classes:
            return False
        return isinstance(present(self.classes[recv.name].fields.get(attr)), BoxFnT)

    def call_field(self, e: ast.Call, f: ast.Attribute) -> Type:
        t = self.expr(f, None, Mode.READ)
        if not isinstance(t, BoxFnT):
            raise error_at(
                e,
                Code.INVALID_CALL,
                f"`{source_text(f)}` may be None here",
                help_only(f"test `{source_text(f)} is not None` before calling it"),
            )
        return self.call_value(e, t, True)

    def unlent(self, e: ast.Name, t: Type, expected: Type | None, use: Mode) -> None:
        if not isinstance(t, FnT) or isinstance(expected, FnT):
            return
        if isinstance(present(expected), BoxFnT) or use is Mode.OWN:
            self.owned_function(e)
        raise error_at(e, Code.LENT_FUNCTION, f"the function `{e.id}` is not a value here", help_only(PASSED))
