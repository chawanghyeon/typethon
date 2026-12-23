import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, CompileError, Fix, error_at, help_only, import_fix, replaced
from typethon.middle.program import CallTarget, Func, Intrinsic, Param, shown_name
from typethon.middle.types import (
    BOOL,
    FLOAT,
    INT,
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
from typethon.syntax.astutil import cleans_up, placed, source_text, starred
from typethon.typeck.context import CheckContext
from typethon.typeck.methods import no_keywords
from typethon.validate.syntax import Module

TASK_METHODS = {
    "cancel": Intrinsic.TASK_CANCEL,
    "done": Intrinsic.TASK_DONE,
    "cancelled": Intrinsic.TASK_CANCELLED,
}
THREADS = (
    "typethon code does not run on the threads of the runtime's pool, whose allocator and exception state "
    "belong to the event loop",
    "call the function in the coroutine, or make it an `async def` and `await` it",
)
UNSUPPORTED = {
    "to_thread": THREADS,
    "run_in_executor": THREADS,
    "wait": (
        "it hands back sets of tasks, and a set here holds values that compare by what they are",
        "`await` each task, `await asyncio.gather(*tasks)`, or bound one with `asyncio.wait_for`",
    ),
    "as_completed": (
        "it hands back coroutines in the order the tasks end, and a coroutine is not a value here",
        "start the tasks with `asyncio.create_task`, and let each put its result in an `asyncio.Queue` that you read",
    ),
    "shield": (
        "awaiting a task here always cancels it with the task that waits",
        "wait on an `asyncio.Event` that the task sets at its end, and read its result with `await` after that",
    ),
    "TaskGroup": (
        "a group of tasks is not built yet",
        "start the tasks with `asyncio.create_task` and `await` each, or `await asyncio.gather(...)`",
    ),
}
SUPPORTED = ("sleep", "create_task", "gather", "wait_for", "run")
FRAME = (
    "a coroutine's frame lives where it is first polled, so a coroutine is only awaited, or passed to "
    "`asyncio.create_task`, `asyncio.gather` or `asyncio.wait_for`"
)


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
    calls: dict[ast.Call, CallTarget]
    consumed: set[ast.expr]
    unpackable: set[ast.expr]

    def start_awaits(self, module: Module) -> None:
        self.asyncio, self.async_entry = module.asyncio, module.async_entry
        self.consumed, self.unpackable, self.discarded = set(), set(), set()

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
        made = self.made_by(operand)
        if made is not None and made.coroutine and made.viewing:
            self.borrowed.add(e)
        if isinstance(t, CoroT) and t.func == "asyncio.gather_list":
            return NONE if e in self.discarded or t.parts[0] == NONE else ListT(t.parts[0])
        return self.gather_type(e, t) if isinstance(t, CoroT) and t.func == "asyncio.gather" else t.result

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
        made = self.made_by(call)
        if made is not None and made.coroutine and made.viewing:
            raise error_at(
                call,
                Code.INVALID_ASYNC,
                f"`{made.name}` returns items it borrows, and a task runs apart from the function that lent them",
                help_only("`await` it where the borrowed items are read"),
            )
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
                "`await` takes a call of a coroutine function, an `asyncio` call or a task variable",
            )
        if not isinstance(t, CoroT | TaskT) or (isinstance(operand, ast.Name) and not isinstance(t, TaskT)):
            raise error_at(operand, Code.INVALID_ASYNC, f"cannot await {show(t)}", help_only(FRAME))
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
        raise error_at(
            e,
            Code.INVALID_ASYNC,
            f"`asyncio.gather` of {', '.join(show(p) for p in t.parts)} gives a list of mixed types in CPython",
            help_only("unpack the results, as in `a, b = await asyncio.gather(f(), g())`"),
        )

    def asyncio_call(self, e: ast.Call, f: ast.Attribute) -> Type:
        if not self.asyncio:
            raise error_at(
                f,
                Code.MISSING_IMPORT,
                f"`asyncio.{f.attr}` is used without `import asyncio`",
                import_fix("asyncio"),
            )
        if f.attr not in SUPPORTED:
            reason = UNSUPPORTED.get(f.attr)
            fix = None if reason is None else help_only(reason[1])
            said = f"`asyncio.{f.attr}` is not supported" + ("" if reason is None else f": {reason[0]}")
            raise error_at(f, Code.UNRESOLVED_IMPORT, said, fix)
        return getattr(self, f"asyncio_{f.attr}")(e)

    def asyncio_run(self, e: ast.Call) -> Type:
        raise error_at(
            e,
            Code.INVALID_ASYNC,
            '`asyncio.run` starts the event loop, so only the `if __name__ == "__main__":` guard calls it',
            help_only("write `asyncio.run(main())` in the guard, and make `main` an `async def`"),
        )

    def asyncio_sleep(self, e: ast.Call) -> Type:
        no_keywords(e)
        (t,) = self.args(e, [(None, Mode.READ)], "`asyncio.sleep`")
        if t not in (INT, FLOAT):
            raise error_at(
                e.args[0], Code.INVALID_ARGUMENT_TYPE, f"`asyncio.sleep` waits int or float seconds, not {show(t)}"
            )
        self.calls[e] = Intrinsic.SLEEP_OF
        return CoroT("asyncio.sleep", NONE)

    def asyncio_create_task(self, e: ast.Call) -> Type:
        no_keywords(e)
        self.arity(e, self.arguments.get(e, e.args), 1, "`asyncio.create_task`")
        (t,) = self.spawned(e, "`asyncio.create_task`")
        self.calls[e] = Intrinsic.SPAWN
        return TaskT(NONE if t.result == NONE else t.result)

    def asyncio_gather(self, e: ast.Call) -> Type:
        if any(k.arg == "return_exceptions" for k in e.keywords):
            raise error_at(
                e,
                Code.INVALID_ASYNC,
                "`asyncio.gather(..., return_exceptions=True)` gives a list that holds results and exceptions, "
                "which has no one type",
                help_only("await each task in a `try`, or let the first exception end the `gather`"),
            )
        no_keywords(e)
        if len(e.args) == 1 and isinstance(e.args[0], ast.Starred):
            return self.gather_list(e, e.args[0])
        if not e.args or starred(e.args):
            raise error_at(e, Code.UNSUPPORTED_SYNTAX, "`asyncio.gather` takes coroutine calls, written one by one")
        parts = self.spawned(e, "`asyncio.gather`")
        self.calls[e] = Intrinsic.GATHER_OF
        return CoroT("asyncio.gather", NONE, tuple(t.result for t in parts))

    def gather_list(self, e: ast.Call, star: ast.Starred) -> Type:
        t = self.expr(star.value, None, Mode.READ)
        if not (isinstance(t, ListT) and isinstance(t.elem, TaskT)):
            raise error_at(
                star.value,
                Code.INVALID_ASYNC,
                f"`asyncio.gather(*xs)` takes a list of tasks, or a list comprehension of calls, not {show(t)}",
                help_only("write `asyncio.gather(*[f(x) for x in xs])`, or `*tasks` of a `list[asyncio.Task[T]]`"),
            )
        self.arguments[e] = [star.value]
        self.calls[e] = Intrinsic.GATHER_LIST
        return CoroT("asyncio.gather_list", NONE, (t.elem.result,))

    def spawned(self, e: ast.Call, what: str) -> list[CoroT]:
        given = self.arguments.get(e, e.args)
        found: list[CoroT] = []
        for i, a in enumerate(given):
            if not isinstance(a, ast.Call):
                raise error_at(a, Code.INVALID_ASYNC, f"{what} takes a call of a coroutine function", help_only(FRAME))
            self.consumed.add(a)
            t = self.typed_argument(a, None, Mode.OWN, i, what)
            if not isinstance(t, CoroT) or t.builtin:
                raise error_at(a, Code.INVALID_ASYNC, f"{what} takes a call of a coroutine function, not {show(t)}")
            self.shares_nothing(a, what)
            self.lent_apart(a)
            found.append(t)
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

    def asyncio_wait_for(self, e: ast.Call) -> Type:
        self.bind(e, [("coro", None), ("timeout", None)], "`asyncio.wait_for`")
        given = self.arguments.get(e, e.args)
        self.arity(e, given, 2, "`asyncio.wait_for`")
        coro, limit = given
        if not isinstance(coro, ast.Call | ast.Name):
            raise error_at(
                coro,
                Code.INVALID_ASYNC,
                "`asyncio.wait_for` takes a call of a coroutine function or the variable of a task",
                help_only("assign the task to a variable first"),
            )
        t = self.awaited(coro)
        self.lent_apart(coro)
        seconds = self.typed_argument(limit, None, Mode.READ, 1, "`asyncio.wait_for`")
        if seconds not in (INT, FLOAT):
            raise error_at(
                limit, Code.INVALID_ARGUMENT_TYPE, f"the timeout is int or float seconds, not {show(seconds)}"
            )
        return CoroT("asyncio.wait_for", t.result)

    def task_call(self, e: ast.Call, f: ast.Attribute, t: TaskT) -> Type:
        no_keywords(e)
        if f.attr not in TASK_METHODS:
            raise error_at(f, Code.UNSUPPORTED_SYNTAX, f"`asyncio.Task.{f.attr}` is not supported")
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
            return CoroT("asyncio.anext", t.item, (t,))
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
        return CoroT("asyncio.aclose", NONE, (t,))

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
        fix = help_only(FRAME)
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
