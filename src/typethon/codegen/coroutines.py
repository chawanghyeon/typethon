from collections.abc import Callable
from dataclasses import replace

from typethon.codegen.c_names import ctype, mangle
from typethon.codegen.values import drop, zero
from typethon.middle.intrinsic import Intrinsic
from typethon.middle.library import CText, DerivedCall
from typethon.middle.types import (
    ALWAYS_NONE,
    NONE,
    TASK_ERROR,
    TASK_RESULT,
    CoroT,
    ListT,
    TaskT,
    TupleT,
    Type,
    immutable,
    is_copy,
)
from typethon.mir.body import Await, Body

DONE = -1
TAKEN = -2
FAILED = -3
ASYNC_MARK = "tt_poll_"
TASK_TURNS = 3
GATHER_TURNS = 4


def unboxed(t: CoroT) -> CoroT:
    return replace(t, boxed=False)


def suspensions(body: Body) -> list[tuple[int, Await]]:
    return [(b, blk.terminator) for b, blk in enumerate(body.blocks) if isinstance(blk.terminator, Await)]


def step_function(t: CoroT) -> str:
    return f"tt_step_{mangle(t)}"


def step_prototype(t: CoroT) -> str:
    return f"static bool {step_function(t)}({ctype(t)} *g, tt_task *task, bool closing)"


def poll_prototype(t: CoroT) -> str:
    return f"static bool {ASYNC_MARK}{mangle(t)}(void *p, tt_task *task)"


def drop_prototype(t: CoroT) -> str:
    return f"static void tt_drop_{mangle(t)}(void *p)"


def box_prototypes(t: CoroT) -> list[str]:
    m, boxed = mangle(t), ctype(replace(t, boxed=True))
    return [
        f"static {boxed} tt_box_{m}({ctype(t)} f)",
        f"static void tt_drop_{mangle(replace(t, boxed=True))}({boxed} *p)",
    ]


def spawn_prototypes(t: CoroT) -> list[str]:
    m = mangle(t)
    makers = ("tt_handle *tt_new", "tt_Task tt_spawn", "tt_Task tt_prepare")
    return [f"static {made}_{m}({ctype(t)} f)" for made in makers]


def struct_def(name: str, fields: list[str]) -> str:
    return f"struct {name} {{ int32_t state; TT_PARKED {' '.join(f'{f};' for f in fields)} }};"


def creation(name: str, prototype: str, arg_count: int) -> str:
    stored = "".join(f", ._{i} = _{i}" for i in range(1, arg_count + 1))
    return f"{prototype} {{ return ({name}){{.state = 0{stored}}}; }}"


def cancelled(a: Await) -> str:
    return f"tt_cancel_raise(task, {a.span.line});"


def entered(k: int, leaving: str, following: str) -> str:
    return f"    case {k}: TT_UNPARK(g) if (closing) {{ {leaving} }} {following}"


def resumed(k: int, block: int, a: Await, site: str | None) -> str:
    stop = f"if (tt_cancel_taken(task)) {{ {cancelled(a)} {site}goto bb{a.unwind}; }} "
    return entered(k, f"goto bb{a.unwind};", f"{'' if site is None else stop}goto bb{block};")


def dispatch(body: Body, leaves: dict[int, str]) -> list[str]:
    cases = [resumed(k, b, a, leaves.get(b)) for k, (b, a) in enumerate(suspensions(body), 1)]
    return [
        "    (void)task; (void)closing; TT_ENTER",
        "    switch (g->state) {",
        "    case 0: goto bb0;",
        *cases,
        "    default: return true;",
        "    }",
    ]


def undriven(a: Await) -> str:
    ignored = f'tt_raise(TT_RUNTIME_ERROR, "coroutine ignored GeneratorExit", {a.span.line});'
    return f"if (!task) {{ {ignored} goto bb{a.unwind}; }}"


def limit_raised(a: Await, limit: str) -> str:
    return f"tt_limit_raise({limit}, task, {a.span.line});"


def limit_entry(a: Await, k: int, limit: str, t: CoroT, future: str) -> str:
    if t.func == "$future_join":
        return f"tt_join_limit({future}, {limit}, task);"
    turns = GATHER_TURNS if t.func in ("$future_gather", "$future_gather_list") else TASK_TURNS
    dropped = f"if (({limit})->slot == 0) {{ {drop(t, future)} }}"
    waits = f"if (tt_limit_turns({limit}, task, {turns})) {{ TT_PARK(g) g->state = {k}; return false; }}"
    late = f"if (tt_cancel_taken(task)) {cancelled(a)} else tt_raise_empty(TT_TIMEOUT_ERROR, {a.span.line});"
    return f"if (({limit})->due == 0) {{ {dropped} {waits} {late} goto bb{a.unwind}; }}"


def polled_apart(limit: str, polled: str) -> str:
    return f"tt_limit_left({limit}, (tt_limit_apart({limit}), {polled}))"


def limited(a: Await, limit: str, entry: str, leaf: bool) -> str:
    if not leaf:
        return f"{entry} tt_limit_poll({limit}, task);"
    stopped = f"{cancelled(a)} {limit_raised(a, limit)} goto bb{a.unwind};"
    return f"{entry} if (tt_limit_poll({limit}, task) && tt_cancel_taken(task)) {{ {stopped} }}"


def poll_function(t: CoroT) -> str:
    return f"{poll_prototype(t)} {{ return {step_function(t)}(p, task, false); }}"


def unstarted(owned: list[tuple[int, Type]]) -> str:
    return " ".join(drop(ty, f"&g->_{i}") for i, ty in owned)


def closed(step: str) -> str:
    return f"tt_suspended kept = tt_close_begin(); (void){step}; tt_close_end(kept);"


def drop_function(t: CoroT, owned: list[tuple[int, Type]], result: Type) -> str:
    finished = "" if result == NONE or is_copy(result) else drop(result, "&g->_0")
    close = closed(f"{step_function(t)}(g, NULL, true)")
    return (
        f"{drop_prototype(t)} {{ {ctype(t)} *g = p; if (g->state > 0) {{ {close} }} "
        f"else if (g->state == 0) {{ {unstarted(owned)} }} else if (g->state == {DONE}) {{ {finished} }} "
        f"g->state = {TAKEN}; }}"
    )


def box_functions(t: CoroT) -> list[str]:
    m, boxed = mangle(t), replace(t, boxed=True)
    new, free = box_prototypes(t)
    return [
        f"{new} {{ {ctype(boxed)} p = tt_alloc(sizeof({ctype(t)})); *p = f; return p; }}",
        f"{free} {{ if (*p) {{ tt_drop_{m}(*p); tt_free(*p); *p = NULL; }} }}",
    ]


def spawn_functions(t: CoroT, result: Type) -> list[str]:
    m, c = mangle(t), ctype(t)
    made, spawned, prepared = spawn_prototypes(t)
    target = "" if result == NONE else f" h->result = &(({c} *)h->frame)->_0;"
    return [
        f"{made} {{ tt_handle *h = tt_handle_new(sizeof({c}), {ASYNC_MARK}{m}, tt_drop_{m}); "
        f"memcpy(h->frame, &f, sizeof({c}));{target} return h; }}",
        f"{spawned} {{ tt_handle *h = tt_new_{m}(f); tt_task_spawn(&h->task); return h; }}",
        f"{prepared} {{ return tt_prepare_Acall(tt_new_{m}(f)); }}",
    ]


def run_prototype(t: CoroT, result: Type) -> str:
    return f"static {'void' if result == NONE else ctype(result)} tt_run_{mangle(t)}({ctype(t)} f)"


def run_function(t: CoroT, result: Type) -> str:
    taken = "" if result == NONE else f"{ctype(result)} r = {zero(result)};"
    read = f"r = *({ctype(result)} *)h->result; *(int32_t *)h->frame = {TAKEN};"
    found = "" if result == NONE else f"if (!tt_unwinding && h->task.state == TT_TASK_DONE) {{ {read} }}"
    ret = "" if result == NONE else "return r;"
    made, left = f"tt_handle *h = tt_new_{mangle(t)}(f);", "tt_drop_Task(&h); tt_handles_leave();"
    return f"{run_prototype(t, result)} {{ {made} {taken} tt_run_end(h); {found} {left} {ret} }}"


def declarations(t: CoroT, result: Type) -> list[str]:
    protos = [step_prototype(t), poll_prototype(t), drop_prototype(t), *box_prototypes(t), *spawn_prototypes(t)]
    return [f"{p};" for p in [*protos, run_prototype(t, result)]]


def glue(t: CoroT, result: Type) -> list[str]:
    return [*box_functions(t), *spawn_functions(t, result), run_function(t, result)]


def claimed(handle: str, t: Type) -> str:
    return "" if is_copy(t) else f"tt_job_claim({handle});"


def result_of(handle: str, t: Type) -> str:
    return f"*({ctype(t)} *){handle}->result"


def shared_result(handle: str, t: Type) -> str:
    held = f"({ctype(t)} *){handle}->result"
    return f"*{held}" if is_copy(t) else f"tt_copy_{mangle(t)}({held})"


def taken_join(dest: str, joined: str, result: Type, unwind: int | None) -> list[str]:
    job = f"{joined}.job"
    if immutable(result):
        return [f"{dest} = {shared_result(job, result)};"]
    return [f"if (!tt_job_claim({job})) {{ goto bb{unwind}; }}", f"{dest} = {result_of(job, result)};"]


def taken_result(job: str, t: Type) -> str:
    held = ALWAYS_NONE if t == NONE else t
    return f"{ctype(held)} v = {zero(held) if t == NONE else result_of(job, t)};"


def taken_once(t: Type) -> bool:
    return isinstance(t, TaskT) and t.result != NONE and not immutable(t.result)


def taken_part(job: str, t: Type) -> str:
    if not isinstance(t, TaskT):
        return f"{claimed(job, t)} {{ {taken_result(job, t)}"
    if t.result == NONE or taken_once(t):
        return f"{{ {taken_result(job, t.result)}"
    return f"{{ {ctype(t.result)} v = {shared_result(job, t.result)};"


def taken_gather(dest: str, gathered: str, target: Type, parts: tuple[Type, ...], unwind: int | None) -> list[str]:
    jobs = [f"{gathered}.jobs[{i}]" for i in range(len(parts))]
    alone = [job for job, t in zip(jobs, parts, strict=True) if taken_once(t)]
    claims = f"tt_jobs_claim((tt_handle *[]){{{', '.join(alone)}}}, {len(alone)})"
    claim = [f"if (!{claims}) {{ goto bb{unwind}; }}"] if alone else []
    steps = [taken_part(job, t) for job, t in zip(jobs, parts, strict=True)]
    if isinstance(target, ListT):
        fill = [f"{s} {dest}.data[{i}] = v; }}" for i, s in enumerate(steps)]
        return [*claim, f"{dest} = tt_new_{mangle(target)}({len(parts)});", *fill, f"{dest}.len = {len(parts)};"]
    assert isinstance(target, TupleT)
    return [*claim, *(f"{s} {dest}.f{i} = v; }}" for i, s in enumerate(steps))]


def taken_gather_list(dest: str, gathered: str, target: Type, unwind: int | None) -> list[str]:
    assert isinstance(target, ListT)
    item, m = target.elem, mangle(target)
    jobs = f"{gathered}.jobs"
    shared = is_copy(item) or immutable(item)
    take = f"{dest}.data[i] = {(shared_result if shared else result_of)(f'{jobs}[i]', item)};"
    claim = [] if shared else [f"if (!tt_jobs_claim({jobs}, {gathered}.n)) {{ goto bb{unwind}; }}"]
    return [
        *claim,
        f"{dest} = tt_new_{m}({gathered}.n);",
        f"for (int64_t i = 0; i < {gathered}.n; i++) {{ {take} }}",
        f"{dest}.len = {gathered}.n;",
    ]


def sleep_of(types: list[Type], args: list[str], line: int) -> str:
    return f"tt_sleep_new((double)({args[0]}), {line})"


def gather_of(types: list[Type], args: list[str], line: int) -> str:
    return f"tt_gather_new((tt_Task[]){{{', '.join(args)}}}, {len(args)})"


ASYNC_INTRINSICS: dict[Intrinsic, str | Callable[[list[Type], list[str], int], str]] = {
    Intrinsic.SLEEP_OF: sleep_of,
    Intrinsic.SPAWN: "tt_spawn_{m}({0})",
    Intrinsic.PREPARE: "tt_prepare_{m}({0})",
    Intrinsic.RUN_LOOP: "tt_run_{m}({0})",
    Intrinsic.GATHER_OF: gather_of,
    Intrinsic.GATHER_LIST: "tt_gather_copy(({0})->data, ({0})->len)",
    Intrinsic.JOIN_OF: "tt_join_new({0})",
    Intrinsic.TASK_CANCEL: "tt_task_cancel_call({0})",
    Intrinsic.TASK_DONE: "tt_task_done_call({0})",
    Intrinsic.TASK_CANCELLED: "tt_task_cancelled_call({0})",
    Intrinsic.ANEXT: "tt_anext_{m}({0})",
    Intrinsic.ACLOSE: "tt_aclose_{m}({0})",
}


def task_result(call: DerivedCall) -> CText:
    t, name = call.result, f"tt_task_result_{mangle(call.result)}"
    if t == NONE:
        return CText(f"(void)tt_task_ended({call.args[0]}, {call.line})")
    handle, lacking = "(*t)", f"return {zero(t)};"
    claim = "" if immutable(t) else f"if (!tt_job_claim({handle})) {lacking} "
    read = shared_result(handle, t) if immutable(t) else result_of(handle, t)
    made = (
        f"static {ctype(t)} {name}(tt_Task *t, int line) "
        f"{{ if (!tt_task_ended(t, line)) {lacking} {claim}return {read}; }}"
    )
    return CText(f"{name}({call.args[0]}, {call.line})", (made,))


def task_error(call: DerivedCall) -> CText:
    ct, m = ctype(call.result), mangle(call.result)
    made = (
        f"static {ct} tt_task_exception(tt_Task *t, int line) {{ if (!tt_task_settled(t, line) || !(*t)->task.failed) "
        f"return ({ct}){{0}}; return tt_some_{m}(tt_copy_exception(&(*t)->task.error)); }}"
    )
    return CText(f"tt_task_exception({call.args[0]}, {call.line})", (made,))


TASK_CALLS: dict[str, Callable[[DerivedCall], CText]] = {TASK_RESULT: task_result, TASK_ERROR: task_error}
