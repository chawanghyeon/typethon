import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, Fix, error_at, help_only, replaced
from typethon.middle.program import Func, Intrinsic, Param, shown_name
from typethon.middle.types import BOOL, NONE, AsyncIterT, ClassT, CoroT, ListT, Mode, TaskT, TupleT, Type, is_copy, show
from typethon.syntax.astutil import source_text
from typethon.syntax.flow import cleans_up
from typethon.typeck.arguments import no_keywords, typed_argument, typed_arguments
from typethon.typeck.method_calls import changed_in_place, receive
from typethon.typeck.never_returns import target_function
from typethon.typeck.state import FnCtxt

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


def frame_rule(cx: FnCtxt) -> Fix:
    return help_only(" ".join((FRAME, *cx.libraries.task_starts)))


def waited(cx: FnCtxt, operand: ast.expr) -> Type:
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
    t = awaited(cx, operand)
    if lending_coroutine(cx, operand) is not None:
        cx.lookups.add(e)
    if isinstance(t, CoroT) and t.func == "$future_gather_list":
        return NONE if e in cx.discarded or t.parts[0] == NONE else ListT(t.parts[0])
    return gather_type(cx, e, t) if isinstance(t, CoroT) and t.func == "$future_gather" else t.result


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
    if isinstance(operand, ast.Name):
        t = cx.enter.expr(cx, operand, None, Mode.READ)
    elif isinstance(operand, ast.Call):
        t = cx.enter.expr(cx, operand, None, Mode.OWN)
    else:
        raise error_at(
            operand,
            Code.INVALID_ASYNC,
            "`await` takes a call of a coroutine function or a task variable",
        )
    if not isinstance(t, CoroT | TaskT) or (isinstance(operand, ast.Name) and not isinstance(t, TaskT)):
        raise error_at(operand, Code.INVALID_ASYNC, f"cannot await {show(t)}", frame_rule(cx))
    return t


def gather_type(cx: FnCtxt, e: ast.Await, t: CoroT) -> Type:
    if e in cx.discarded:
        return NONE
    if e in cx.unpackable and NONE not in t.parts:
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


def spawned(cx: FnCtxt, e: ast.Call, what: str) -> list[Type]:
    given = cx.arguments.get(e, e.args)
    found: list[Type] = []
    for i, a in enumerate(given):
        if not isinstance(a, ast.Call):
            raise error_at(a, Code.INVALID_ASYNC, f"{what} takes a call of a coroutine function", frame_rule(cx))
        cx.consumed.add(a)
        t = typed_argument(cx, a, (None, Mode.OWN), i, what)
        if not isinstance(t, CoroT) or t.builtin:
            raise error_at(a, Code.INVALID_ASYNC, f"{what} takes a call of a coroutine function, not {show(t)}")
        shares_nothing(cx, a, what)
        lent_apart(cx, a)
        found.append(t.result)
    return found


def shares_nothing(cx: FnCtxt, call: ast.Call, what: str) -> None:
    callee = made_by(cx, call)
    shared = None if callee is None else shared_parameter(callee, called_on_module_value(cx, call))
    if shared is not None:
        raise error_at(
            call,
            Code.INVALID_ASYNC,
            f"{what} runs `{callee.name if callee else ''}` as a task of its own, which cannot borrow "
            f"`{shared.name}`: the caller could change it while the task waits",
            shared_advice(shared),
        )


def called_on_module_value(cx: FnCtxt, call: ast.Call) -> bool:
    f = call.func
    return isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id in cx.module.values


def task_call(cx: FnCtxt, e: ast.Call, f: ast.Attribute, t: TaskT) -> Type:
    no_keywords(e)
    if f.attr not in TASK_METHODS:
        raise error_at(f, Code.UNSUPPORTED_SYNTAX, f"`{f.attr}` of a task is not supported")
    typed_arguments(cx, e, [], f"`{f.attr}`")
    receive(cx, f.value, t, Mode.READ)
    cx.calls[e] = TASK_METHODS[f.attr]
    return BOOL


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
    shared = shared_parameter(func)
    if shared is not None and cleans_up(func.node):
        raise error_at(
            func.node,
            Code.INVALID_ASYNC,
            f"`{func.name}` cleans up at a `yield`, which CPython runs later in a task of its own once the "
            f"generator is dropped, so it cannot borrow `{shared.name}`",
            owned_advice(shared),
        )


def unconsumed(cx: FnCtxt, e: ast.expr) -> None:
    if e in cx.consumed:
        return
    fix = frame_rule(cx)
    if cx.current().asynchronous:
        fix = Fix("await it", Applicability.UNSAFE, (replaced(e, f"await {source_text(e)}"),))
    raise error_at(e, Code.INVALID_ASYNC, f"`{source_text(e)}` makes a coroutine that nothing awaits", fix)


def shared_parameter(callee: Func, static_receiver: bool = False) -> Param | None:
    for i, p in enumerate(callee.params):
        if static_receiver and i == 0 and p.mode is Mode.READ:
            continue
        if p.mode is Mode.INOUT or (p.mode is Mode.READ and not is_copy(p.type)):
            return p
    return None
