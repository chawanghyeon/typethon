import ast
from collections.abc import Collection
from dataclasses import replace

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Fix, error_at, help_only
from typethon.middle.callables import called_future
from typethon.middle.contracts import contract_fix
from typethon.middle.function_names import shown_name
from typethon.middle.intrinsic import Intrinsic
from typethon.middle.program import DerivedFn, Func, Param
from typethon.middle.types import (
    ALWAYS_NONE,
    BOOL,
    EXCEPTION,
    LOST,
    NONE,
    TASK_ERROR,
    TASK_RESULT,
    AsyncIterT,
    BoxFnT,
    CoroT,
    FnT,
    Kind,
    ListT,
    Mode,
    OptT,
    TaskT,
    TupleT,
    Type,
    immutable,
    is_copy,
    present,
    show,
)
from typethon.syntax.astutil import source_text
from typethon.syntax.expressions import access_path, is_none, is_place
from typethon.syntax.flow import cleans_up
from typethon.typeck.arguments import no_keywords, typed_argument, typed_arguments
from typethon.typeck.method_calls import changed_in_place, receive
from typethon.typeck.never_returns import target_function
from typethon.typeck.none_asserts import held_help
from typethon.typeck.open_steps import open_await, refuse_started
from typethon.typeck.places import named_variable
from typethon.typeck.state import FnCtxt

TASK_METHODS = {
    "cancel": Intrinsic.TASK_CANCEL,
    "done": Intrinsic.TASK_DONE,
    "cancelled": Intrinsic.TASK_CANCELLED,
    "result": DerivedFn(TASK_RESULT),
    "exception": DerivedFn(TASK_ERROR),
}
FRAME = "a coroutine's frame lives where it is first polled, so a coroutine is only awaited, or passed to"


def owned_advice(shared: Param) -> Fix:
    if shared.captured:
        return help_only(f"`{shared.name}` is read from the function around it: take it as an `own[...]` parameter")
    return help_only(f"pass `{shared.name}` as an owned value, such as `own[...]`, or a copy")


def shared_advice(cx: FnCtxt, callee: Func, shared: Param, given: ast.expr | None) -> Fix:
    if shared.name == "self":
        started = f"`x.{callee.name.rpartition('.')[2]}(...)`" if callee.receiver else "the task with it"
        return help_only(
            f"tasks share module values only: write `x = {show(shared.type)}(...)` at the top of the file, and start "
            f"{started} from a function"
        )
    name = given.id if isinstance(given, ast.Name) else shared.name
    apart = f"when only this task uses it, take it as `{shared.name}: own[{show(shared.type)}]`"
    advice = f"tasks share module values only: move `{name}` to the top of the file, or, {apart}"
    if shared.mode is Mode.READ and not shared.captured:
        return replace(contract_fix(cx, callee.name, shared, Mode.OWN), instead=advice)
    return help_only(advice)


def forget_changes(cx: FnCtxt, given: list[ast.expr]) -> None:
    for root in [access_path(e)[0] for e in given]:
        if isinstance(root, ast.Name):
            cx.current().changed.pop(cx.bindings.key(root), None)


def frame_rule(cx: FnCtxt) -> Fix:
    return help_only(" ".join((FRAME, *cx.libraries.task_starts)))


def waited(cx: FnCtxt, operand: ast.expr, what: str) -> Type:
    refuse_started(cx, operand, what)
    t = awaited(cx, operand)
    lent_apart(cx, operand)
    return t.result


def infer_Await(cx: FnCtxt, e: ast.Await, expected: Type | None, use: Mode) -> Type:
    func = cx.current()
    if not func.asynchronous:
        raise error_at(
            e,
            Code.INVALID_ASYNC,
            "`await` is used outside an `async def`",
            help_only("make the function `async def`, or call a plain function"),
        )
    operand = e.value
    opened = open_await(cx, e, expected)
    if opened is not None:
        return opened
    t = awaited(cx, operand)
    if lending_coroutine(cx, operand) is not None:
        cx.lookups.add(e)
    call = operand
    if isinstance(t, CoroT) and t.func == "$future_wait_for" and isinstance(operand, ast.Call):
        call = cx.arguments[operand][0]
        t = cx.types[call]
    if isinstance(t, CoroT) and t.func == "$future_gather_list":
        return NONE if e in cx.discarded or t.parts[0] == NONE else ListT(t.parts[0])
    if isinstance(t, CoroT) and t.func == "$future_gather":
        return gather_type(cx, e, call, t)
    assert isinstance(t, CoroT | TaskT)
    return t.result


def awaited(cx: FnCtxt, operand: ast.expr) -> CoroT | TaskT:
    cx.consumed.add(operand)
    return awaitable(cx, operand)


def made_by(cx: FnCtxt, operand: ast.expr) -> Func | None:
    name = target_function(cx, operand)
    return None if name is None else cx.funcs.get(name)


def lending_coroutine(cx: FnCtxt, operand: ast.expr) -> Func | None:
    callee = made_by(cx, operand)
    return callee if callee is not None and callee.coroutine and callee.lends else None


def lent_apart(cx: FnCtxt, call: ast.expr) -> None:
    callee = made_by(cx, call)
    if callee is not None and callee.coroutine:
        callee.lendable = False
    if callee is not None and callee.coroutine and callee.lends:
        message = f"`{shown_name(callee.name)}` lends its result as `borrow[...]`, which a task cannot hold"
        raise error_at(call, Code.INVALID_ASYNC, message, help_only("`await` it directly, or return a copy"))


def awaitable(cx: FnCtxt, operand: ast.expr) -> CoroT | TaskT:
    stored = is_place(operand)
    if not stored and not isinstance(operand, ast.Call):
        raise error_at(
            operand,
            Code.INVALID_ASYNC,
            "`await` takes a call of a coroutine function or a task",
            help_only("keep the task in a variable first, and await the variable"),
        )
    t = cx.enter.expr(cx, operand, None, Mode.READ if stored else Mode.OWN)
    if not isinstance(t, CoroT | TaskT) or (stored and not isinstance(t, TaskT)):
        maybe = isinstance(t, OptT) and isinstance(t.inner, TaskT)
        fix = held_help(cx, operand, t) if maybe else frame_rule(cx)
        raise error_at(operand, Code.INVALID_ASYNC, f"cannot await {show(t)}", fix)
    return t


def gather_type(cx: FnCtxt, e: ast.Await, call: ast.expr, t: CoroT) -> Type:
    parts = [part.result if isinstance(part, TaskT) else part for part in t.parts]
    if e in cx.discarded:
        return NONE
    if e in cx.unpackable:
        return TupleT(tuple(ALWAYS_NONE if part == NONE else part for part in parts))
    if len(set(parts)) == 1 and parts[0] != NONE:
        return ListT(parts[0])
    if set(parts) == {NONE}:
        return NONE
    name = source_text(call.func if isinstance(call, ast.Call) else call)
    written = f"{name}(f(), g())"
    if call is not e.value and isinstance(e.value, ast.Call):
        written = f"{source_text(e.value.func)}({written}, seconds)"
    raise error_at(
        e,
        Code.INVALID_ASYNC,
        f"`{name}` of {', '.join(map(show, parts))} gives a list of mixed types in CPython",
        help_only(f"unpack the results, as in `a, b = await {written}`"),
    )


def spawned(cx: FnCtxt, e: ast.Call, what: str, takes_tasks: bool = False) -> list[Type]:
    given = cx.arguments.get(e, e.args)
    found: list[Type] = []
    for i, a in enumerate(given):
        if not isinstance(a, ast.Call) and not (takes_tasks and is_place(a)):
            raise error_at(a, Code.INVALID_ASYNC, f"{what} takes a call of a coroutine function", frame_rule(cx))
        refuse_started(cx, a, what)
        cx.consumed.add(a)
        t = typed_argument(cx, a, (None, Mode.OWN if isinstance(a, ast.Call) else Mode.READ), i, what)
        if takes_tasks and isinstance(t, TaskT):
            found.append(t)
            continue
        if not isinstance(a, ast.Call) or not isinstance(t, CoroT) or (t.builtin and called_future(t) is None):
            raise error_at(a, Code.INVALID_ASYNC, f"{what} takes a call of a coroutine function, not {show(t)}")
        lent_apart(cx, a)
        shares_nothing(cx, a, what)
        value_shares_nothing(cx, a, what)
        found.append(t.result)
    return found


def shares_nothing(cx: FnCtxt, call: ast.Call, what: str) -> None:
    callee = made_by(cx, call)
    given = {} if callee is None else arguments_given(cx, callee, call)
    shared = (
        []
        if callee is None
        else shared_parameters(callee, {i for i, a in given.items() if is_none(a) or module_value(cx, a)})
    )
    if callee is not None and shared:
        names = " and ".join(f"`{callee.params[i].name}`" for i in shared)
        forget_changes(cx, [*given.values(), *([call.func.value] if isinstance(call.func, ast.Attribute) else [])])
        raise error_at(
            call,
            Code.INVALID_ASYNC,
            f"{what} runs `{shown_name(callee.name)}` as a task of its own, which cannot borrow {names}: "
            "the caller could change it while the task waits",
            shared_advice(cx, callee, callee.params[shared[0]], given.get(shared[0])),
        )


def value_shares_nothing(cx: FnCtxt, call: ast.Call, what: str) -> None:
    if called_future(cx.types.get(call)) is None:
        return
    callee, *given = cx.arguments[call]
    sig = present(cx.types[callee])
    if isinstance(sig, FnT):
        text = f"{what} runs `{source_text(callee)}` as a task of its own, which may outlive the function lent to it"
        raise error_at(callee, Code.INVALID_ASYNC, text, owned_callee(cx, callee))
    assert isinstance(sig, BoxFnT)
    for a, (t, mode) in zip(given, sig.sig.taken, strict=True):
        copied = is_none(a) or (mode is Mode.READ and (immutable(t) or module_value(cx, a)))
        if mode is not Mode.OWN and not copied:
            raise error_at(
                a,
                Code.INVALID_ASYNC,
                f"{what} runs `{source_text(callee)}` as a task of its own, which cannot borrow `{source_text(a)}`: "
                "the caller could change it while the task waits",
                help_only(f"write `own[{show(t)}]` in the `Callable[[...], Awaitable[...]]`, and hand the value over"),
            )


def owned_callee(cx: FnCtxt, callee: ast.expr) -> Fix:
    func = cx.current()
    name = callee.id if isinstance(callee, ast.Name) else None
    param = next((p for p in func.params if p.name == name and not p.captured), None)
    if param is None or param.name in func.patterns:
        return help_only("take it as `own[Callable[...]]`")
    return contract_fix(cx, func.name, param, Mode.OWN)


def arguments_given(cx: FnCtxt, callee: Func, call: ast.Call) -> dict[int, ast.expr]:
    receiver = [call.func.value] if callee.receiver and isinstance(call.func, ast.Attribute) else []
    return dict(enumerate([*receiver, *cx.arguments.get(call, call.args)]))


def module_value(cx: FnCtxt, given: ast.expr) -> bool:
    var = named_variable(cx, given)
    return var is not None and var.kind is Kind.GLOBAL


def task_call(cx: FnCtxt, e: ast.Call, f: ast.Attribute, t: TaskT) -> Type:
    no_keywords(e)
    if f.attr not in TASK_METHODS:
        raise error_at(f, Code.UNSUPPORTED_SYNTAX, f"`{f.attr}` of a task is not supported")
    typed_arguments(cx, e, [], f"`{f.attr}`")
    receive(cx, f.value, t, Mode.READ)
    cx.calls[e] = TASK_METHODS[f.attr]
    return {"result": t.result, "exception": OptT(EXCEPTION)}.get(f.attr, BOOL)


def async_iter_call(cx: FnCtxt, e: ast.Call, f: ast.Attribute, t: AsyncIterT) -> Type:
    no_keywords(e)
    if f.attr != "aclose" or not isinstance(f.value, ast.Name):
        raise error_at(
            f,
            Code.UNSUPPORTED_SYNTAX,
            f"`{f.attr}` of an async generator is not supported; `async for` and `aclose()` on its variable are",
        )
    typed_arguments(cx, e, [], "`aclose`")
    changed_in_place(cx, f.value, t)
    cx.uses[f.value] = Mode.INOUT
    cx.calls[e] = Intrinsic.ACLOSE
    return CoroT("$future_aclose", NONE, (t,), native="Aaclose", framed=True)


def closes_later(func: Func) -> None:
    shared = [func.params[i] for i in shared_parameters(func)]
    if shared and cleans_up(func.node):
        raise error_at(
            func.node,
            Code.INVALID_ASYNC,
            f"`{func.name}` cleans up at a `yield`, which CPython runs later in a task of its own once the "
            f"generator is dropped, so it cannot borrow `{shared[0].name}`",
            owned_advice(shared[0]),
        )


def unconsumed(cx: FnCtxt, e: ast.expr) -> None:
    if e in cx.consumed:
        return
    fix = frame_rule(cx)
    if cx.current().lam:
        fix = help_only("write `Callable[[...], Awaitable[T]]` where the type of this lambda is declared")
    elif cx.current().asynchronous:
        fix = help_only(f"await it here, `await {source_text(e)}`, or start it with `asyncio.create_task`")
    raise error_at(e, Code.INVALID_ASYNC, f"`{source_text(e)}` makes a coroutine that nothing awaits", fix)


def shared_parameters(callee: Func, stays: Collection[int] = ()) -> list[int]:
    params = [(i, p) for i, p in enumerate(callee.params) if i not in stays]
    return [
        i for i, p in params if p.mode is Mode.INOUT or (p.mode is Mode.READ and not is_copy(p.type) and p.type != LOST)
    ]
