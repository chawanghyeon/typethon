import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, CompileError, Fix, error_at, help_only, replaced
from typethon.middle.library import Libraries
from typethon.middle.program import CallTarget, Func, Intrinsic, Param, shown_name
from typethon.middle.types import (
    BOOL,
    NONE,
    AsyncIterT,
    ClassT,
    CoroT,
    ListT,
    Mode,
    TaskT,
    TupleT,
    Type,
    is_copy,
    show,
)
from typethon.syntax.astutil import cleans_up, placed, source_text
from typethon.typeck.context import CheckContext
from typethon.typeck.methods import no_keywords
from typethon.validate.syntax import Module

TASK_METHODS = {
    "cancel": Intrinsic.TASK_CANCEL,
    "done": Intrinsic.TASK_DONE,
    "cancelled": Intrinsic.TASK_CANCELLED,
}
FRAME = "a coroutine's frame lives where it is first polled, so a coroutine is only awaited, or passed to"


def owned_advice(shared: Param) -> Fix:
    if shared.captured:
        return help_only(f"`{shared.name}` is read from the function around it: take it as an `own[...]` parameter")
    return help_only(f"pass `{shared.name}` as an owned value, such as `own[...]`, or a copy")


def shared_advice(shared: Param) -> Fix:
    if not isinstance(shared.type, ClassT):
        return owned_advice(shared)
    name = shared.type.name
    return help_only(
        f"tasks share an object that one variable holds: make it as `x = {name}(...)` in the function that starts "
        "them, and store it in no field, list or dict"
    )


class Awaits(CheckContext):
    libraries: Libraries
    calls: dict[ast.Call, CallTarget]
    consumed: set[ast.expr]
    unpackable: set[ast.expr]

    def start_awaits(self, module: Module) -> None:
        self.async_entry = module.async_entry
        self.consumed, self.unpackable, self.discarded = set(), set(), set()

    def frame_rule(self) -> Fix:
        return help_only(" ".join((FRAME, *self.libraries.task_starts)))

    def waited(self, operand: ast.expr) -> Type:
        t = self.awaited(operand)
        self.lent_apart(operand)
        return t.result

    def infer_Await(self, e: ast.Await, expected: Type | None, use: Mode) -> Type:
        func = self.current()
        if not func.asynchronous:
            raise error_at(
                e,
                Code.INVALID_ASYNC,
                "`await` is used outside an `async def`",
                help_only("make the function `async def`, or call a plain function"),
            )
        operand = e.value
        t = self.awaited(operand)
        if self.lending_coroutine(operand) is not None:
            self.lookups.add(e)
        if isinstance(t, CoroT) and t.func == "$future_gather_list":
            return NONE if e in self.discarded or t.parts[0] == NONE else ListT(t.parts[0])
        return self.gather_type(e, t) if isinstance(t, CoroT) and t.func == "$future_gather" else t.result

    def awaited(self, operand: ast.expr) -> CoroT | TaskT:
        self.consumed.add(operand)
        return self.awaitable(operand)

    def made_by(self, operand: ast.expr) -> Func | None:
        name = self.target_function(operand)
        return None if name is None else self.funcs.get(name)

    def lending_coroutine(self, operand: ast.expr) -> Func | None:
        callee = self.made_by(operand)
        return callee if callee is not None and callee.coroutine and callee.lends else None

    def lent_apart(self, call: ast.expr) -> None:
        callee = self.lending_coroutine(call)
        if callee is not None:
            if self.module.modes.refuse(callee):
                raise CompileError()
            message = f"`{shown_name(callee.name)}` lends its result as `borrow[...]`, which a task cannot hold"
            raise error_at(call, Code.INVALID_ASYNC, message, help_only("`await` it directly, or return a copy"))

    def awaitable(self, operand: ast.expr) -> CoroT | TaskT:
        if isinstance(operand, ast.Name):
            t = self.expr(operand, None, Mode.READ)
        elif isinstance(operand, ast.Call):
            t = self.expr(operand, None, Mode.OWN)
        else:
            raise error_at(
                operand,
                Code.INVALID_ASYNC,
                "`await` takes a call of a coroutine function or a task variable",
            )
        if not isinstance(t, CoroT | TaskT) or (isinstance(operand, ast.Name) and not isinstance(t, TaskT)):
            raise error_at(operand, Code.INVALID_ASYNC, f"cannot await {show(t)}", self.frame_rule())
        return t

    def gather_type(self, e: ast.Await, t: CoroT) -> Type:
        if e in self.discarded:
            return NONE
        if e in self.unpackable and NONE not in t.parts:
            return TupleT(t.parts)
        if len(set(t.parts)) == 1 and t.parts[0] != NONE:
            return ListT(t.parts[0])
        if set(t.parts) == {NONE}:
            return NONE
        name = source_text(e.value.func if isinstance(e.value, ast.Call) else e.value)
        raise error_at(
            e,
            Code.INVALID_ASYNC,
            f"`{name}` of {', '.join(show(p) for p in t.parts)} gives a list of mixed types in CPython",
            help_only(f"unpack the results, as in `a, b = await {name}(f(), g())`"),
        )

    def spawned(self, e: ast.Call, what: str) -> list[Type]:
        given = self.arguments.get(e, e.args)
        found: list[Type] = []
        for i, a in enumerate(given):
            if not isinstance(a, ast.Call):
                raise error_at(a, Code.INVALID_ASYNC, f"{what} takes a call of a coroutine function", self.frame_rule())
            self.consumed.add(a)
            t = self.typed_argument(a, None, Mode.OWN, i, what)
            if not isinstance(t, CoroT) or t.builtin:
                raise error_at(a, Code.INVALID_ASYNC, f"{what} takes a call of a coroutine function, not {show(t)}")
            self.shares_nothing(a, what)
            self.lent_apart(a)
            found.append(t.result)
        return found

    def shares_nothing(self, call: ast.Call, what: str) -> None:
        callee = self.made_by(call)
        shared = None if callee is None else shared_parameter(callee, self.static_receiver(call))
        if shared is not None:
            raise error_at(
                call,
                Code.INVALID_ASYNC,
                f"{what} runs `{callee.name if callee else ''}` as a task of its own, which cannot borrow "
                f"`{shared.name}`: the caller could change it while the task waits",
                shared_advice(shared),
            )

    def static_receiver(self, call: ast.Call) -> bool:
        f = call.func
        return isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id in self.module.values

    def task_call(self, e: ast.Call, f: ast.Attribute, t: TaskT) -> Type:
        no_keywords(e)
        if f.attr not in TASK_METHODS:
            raise error_at(f, Code.UNSUPPORTED_SYNTAX, f"`{f.attr}` of a task is not supported")
        self.args(e, [], f"`{f.attr}`")
        self.receive(f.value, t, Mode.READ)
        self.calls[e] = TASK_METHODS[f.attr]
        return BOOL

    def anext_call(self, e: ast.Call) -> Type:
        no_keywords(e)
        self.arity(e, e.args, 1, "`anext`")
        source = e.args[0]
        if not isinstance(source, ast.Name):
            raise error_at(
                source,
                Code.INVALID_ASYNC,
                "`anext` takes the variable that holds an async iterator",
                help_only("assign the async generator call to a variable first"),
            )
        t = self.iterated(source)
        if isinstance(t, AsyncIterT):
            self.calls[e] = Intrinsic.ANEXT
            return CoroT("$future_anext", t.item, (t,))
        if self.method_of(t, "__anext__") is None:
            raise error_at(source, Code.INVALID_ARGUMENT_TYPE, f"`anext` takes an async iterator, got {show(t)}")
        f = placed(ast.Attribute(source, "__anext__", ast.Load()), source)
        e.func, e.args = f, []
        return self.call_attribute(e, f)

    def async_iter_call(self, e: ast.Call, f: ast.Attribute, t: AsyncIterT) -> Type:
        no_keywords(e)
        if f.attr != "aclose" or not isinstance(f.value, ast.Name):
            raise error_at(
                f,
                Code.UNSUPPORTED_SYNTAX,
                f"`{f.attr}` of an async generator is not supported; `async for` and `aclose()` on its variable are",
            )
        self.args(e, [], "`aclose`")
        self.changed_in_place(f.value, t)
        self.uses[f.value] = Mode.INOUT
        self.calls[e] = Intrinsic.ACLOSE
        return CoroT("$future_aclose", NONE, (t,))

    def closes_later(self, func: Func) -> None:
        shared = shared_parameter(func)
        if shared is not None and cleans_up(func.node):
            raise error_at(
                func.node,
                Code.INVALID_ASYNC,
                f"`{func.name}` cleans up at a `yield`, which CPython runs later in a task of its own once the "
                f"generator is dropped, so it cannot borrow `{shared.name}`",
                owned_advice(shared),
            )

    def unconsumed(self, e: ast.expr) -> None:
        if e in self.consumed:
            return
        fix = self.frame_rule()
        if self.current().asynchronous:
            fix = Fix("await it", Applicability.UNSAFE, (replaced(e, f"await {source_text(e)}"),))
        raise error_at(e, Code.INVALID_ASYNC, f"`{source_text(e)}` makes a coroutine that nothing awaits", fix)


def shared_parameter(callee: Func, static_receiver: bool = False) -> Param | None:
    for i, p in enumerate(callee.params):
        if static_receiver and i == 0 and p.mode is Mode.READ:
            continue
        if p.mode is Mode.INOUT or (p.mode is Mode.READ and not is_copy(p.type)):
            return p
    return None
