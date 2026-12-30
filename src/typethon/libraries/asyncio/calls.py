import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.libraries.asyncio.loop_forms import RETURNED, SETTLED
from typethon.middle.callables import called_future
from typethon.middle.library import Refusal, Site
from typethon.middle.types import FLOAT, INT, NONE, SLEEP, CoroT, ListT, Mode, TaskT, Type, show
from typethon.syntax.calls import starred
from typethon.syntax.expressions import is_place
from typethon.typeck.arguments import no_keywords

STARTS = "`asyncio.create_task`, `asyncio.gather` or `asyncio.wait_for`"
UNREAD = (
    "await each task in a `try`; where nothing reads the results, write the `await asyncio.gather(...)` "
    "as a statement of its own, which only waits"
)
THREADS = (
    "typethon code does not run on the threads of the runtime's pool, whose allocator and exception state "
    "belong to the event loop",
    "call the function in the coroutine, or make it an `async def` and `await` it",
)
RUN_VALUE = "write an `async def main()` that awaits the call, and `asyncio.run(main())`"
REFUSED = {
    "asyncio.to_thread": Refusal(*THREADS),
    "asyncio.run_in_executor": Refusal(*THREADS),
    "asyncio.wait": Refusal(
        "it hands back sets of tasks, and a set here holds values that compare by what they are",
        "`await` each task, `await asyncio.gather(*tasks)`, or bound one with `asyncio.wait_for`",
    ),
    "asyncio.as_completed": Refusal(
        "it hands back coroutines in the order the tasks end, and a coroutine is not a value here",
        "start the tasks with `asyncio.create_task`, and let each put its result in an `asyncio.Queue` that you read",
    ),
    "asyncio.shield": Refusal(
        "awaiting a task here always cancels it with the task that waits",
        "wait on an `asyncio.Event` that the task sets at its end, and read its result with `await` after that",
    ),
}


def run(site: Site, e: ast.Call, expected: Type | None) -> Type:
    no_keywords(e)
    site.arity(e, e.args, 1, "`asyncio.run`")
    if not isinstance(e.args[0], ast.Call):
        message = "`asyncio.run` takes a call of a coroutine function"
        raise error_at(e.args[0], Code.INVALID_ASYNC, message, help_only("write `asyncio.run(main())`"))
    result = site.waited(e.args[0], "`asyncio.run`")
    if called_future(site.types.get(e.args[0])) is not None:
        message = "`asyncio.run` takes a call of a coroutine function by its name, not one through a variable or field"
        raise error_at(e.args[0], Code.INVALID_ASYNC, message, help_only(RUN_VALUE))
    site.arguments[e] = [e.args[0]]
    site.intrinsic(e, "run_loop")
    return result


def sleep(site: Site, e: ast.Call, expected: Type | None) -> Type:
    no_keywords(e)
    (t,) = site.args(e, [(None, Mode.READ)], "`asyncio.sleep`")
    if t not in (INT, FLOAT):
        raise error_at(
            e.args[0], Code.INVALID_ARGUMENT_TYPE, f"`asyncio.sleep` waits int or float seconds, not {show(t)}"
        )
    site.intrinsic(e, "sleep_of")
    return SLEEP


def task_of(site: Site, e: ast.Call, what: str, intrinsic: str) -> Type:
    no_keywords(e)
    site.arity(e, site.arguments.get(e, e.args), 1, what)
    (result,) = site.spawned(e, what)
    site.intrinsic(e, intrinsic)
    return TaskT(NONE if result == NONE else result)


def create_task(site: Site, e: ast.Call, expected: Type | None) -> Type:
    return task_of(site, e, "`asyncio.create_task`", "spawn")


def prepared(site: Site, e: ast.Call, expected: Type | None) -> Type:
    return task_of(site, e, "`asyncio.gather`", "prepare")


def future_of(e: ast.Call) -> str:
    if any(k.arg == SETTLED for k in e.keywords):
        return "Asettled"
    no_keywords(e)
    return "Agather"


def gather(site: Site, e: ast.Call, expected: Type | None) -> Type:
    if any(k.arg == RETURNED for k in e.keywords):
        raise error_at(
            e,
            Code.INVALID_ASYNC,
            "`asyncio.gather(..., return_exceptions=True)` gives a list that holds results and exceptions, "
            "which has no one type",
            help_only(UNREAD),
        )
    native = future_of(e)
    if len(e.args) == 1 and isinstance(e.args[0], ast.Starred):
        return gather_list(site, e, e.args[0], native)
    if not e.args or starred(e.args):
        raise error_at(e, Code.UNSUPPORTED_SYNTAX, "`asyncio.gather` takes coroutine calls, written one by one")
    results = site.spawned(e, "`asyncio.gather`", takes_tasks=True)
    site.intrinsic(e, "gather_of")
    return CoroT("$future_gather", NONE, tuple(results), native=native)


def gather_list(site: Site, e: ast.Call, star: ast.Starred, native: str) -> Type:
    t = site.expr(star.value, None, Mode.READ)
    if not (isinstance(t, ListT) and isinstance(t.elem, TaskT)):
        raise error_at(
            star.value,
            Code.INVALID_ASYNC,
            f"`asyncio.gather(*xs)` takes a list of tasks, or a list comprehension of calls, not {show(t)}",
            help_only("write `asyncio.gather(*[f(x) for x in xs])`, or `*tasks` of a `list[asyncio.Task[T]]`"),
        )
    site.arguments[e] = [star.value]
    site.intrinsic(e, "gather_list")
    return CoroT("$future_gather_list", NONE, (t.elem.result,), native=native)


def wait_for(site: Site, e: ast.Call, expected: Type | None) -> Type:
    site.bind(e, [("coro", None), ("timeout", None)], "`asyncio.wait_for`")
    given = site.arguments.get(e, e.args)
    site.arity(e, given, 2, "`asyncio.wait_for`")
    coro, limit = given
    if not isinstance(coro, ast.Call) and not is_place(coro):
        raise error_at(
            coro,
            Code.INVALID_ASYNC,
            "`asyncio.wait_for` takes a call of a coroutine function or a task",
            help_only("keep the task in a variable first, and pass the variable"),
        )
    result = site.waited(coro, "`asyncio.wait_for`")
    seconds = site.typed_argument(limit, None, Mode.READ, 1, "`asyncio.wait_for`")
    if seconds not in (INT, FLOAT):
        raise error_at(limit, Code.INVALID_ARGUMENT_TYPE, f"the timeout is int or float seconds, not {show(seconds)}")
    return CoroT("$future_wait_for", result)


CALLS = {
    "asyncio.run": run,
    "asyncio.sleep": sleep,
    "asyncio.create_task": create_task,
    "asyncio.$prepared": prepared,
    "asyncio.gather": gather,
    "asyncio.wait_for": wait_for,
}
