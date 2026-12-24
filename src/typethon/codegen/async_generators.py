from typethon.codegen import generators
from typethon.codegen.c_names import c_function, ctype, mangle
from typethon.codegen.coroutines import closed, resumed, suspensions, unstarted
from typethon.codegen.values import drop
from typethon.middle.types import AsyncIterT, Type, is_copy
from typethon.mir.body import Await, Body

DONE = -1


def frame_type(t: AsyncIterT) -> str:
    return "tt_X" + c_function(t.func)[2:]


def await_state(body: Body, term: Await) -> int:
    return len(generators.suspensions(body)) + [a for _, a in suspensions(body)].index(term) + 1


def dispatch(body: Body, leaves: set[int]) -> list[str]:
    ys = generators.suspensions(body)
    first = len(ys)
    stops = [generators.yield_case(k, y) for k, y in enumerate(ys, 1)]
    waits = [resumed(first + k, b, a, b in leaves) for k, (b, a) in enumerate(suspensions(body), 1)]
    return [
        "    (void)task; TT_ENTER",
        "    if (closing) g->closing = true;",
        "    switch (g->state) {",
        "    case 0: goto bb0;",
        *stops,
        *waits,
        "    default: return true;",
        "    }",
    ]


def step_prototype(t: AsyncIterT) -> str:
    return f"static bool tt_step_{mangle(t)}({frame_type(t)} *g, tt_task *task, bool closing)"


def box_prototype(t: AsyncIterT) -> str:
    return f"static {ctype(t)} tt_box_{mangle(t)}({frame_type(t)} f)"


def drop_prototype(t: AsyncIterT) -> str:
    return f"static void tt_drop_{mangle(t)}({ctype(t)} *p)"


def anext_prototype(t: AsyncIterT) -> str:
    return f"static tt_Aanext tt_anext_{mangle(t)}({ctype(t)} *p)"


def aclose_prototype(t: AsyncIterT) -> str:
    return f"static tt_Aaclose tt_aclose_{mangle(t)}({ctype(t)} *p)"


def declarations(t: AsyncIterT) -> list[str]:
    protos = [step_prototype(t), box_prototype(t), drop_prototype(t), anext_prototype(t), aclose_prototype(t)]
    return [f"{p};" for p in protos]


def erased_step(t: AsyncIterT) -> str:
    m = mangle(t)
    return f"static bool tt_stepv_{m}(void *g, tt_task *task, bool closing) {{ return tt_step_{m}(g, task, closing); }}"


def dispose_function(t: AsyncIterT, owned: list[tuple[int, Type]]) -> str:
    m = mangle(t)
    close = closed(f"tt_step_{m}(g, NULL, true)")
    return (
        f"static void tt_dispose_{m}(void *p) {{ {frame_type(t)} *g = p; "
        f"if (g->state > 0) {{ {close} }} else if (g->state == 0) {{ {unstarted(owned)} }} tt_free(g); }}"
    )


def drop_function(t: AsyncIterT, later: bool, yields: int) -> str:
    m = mangle(t)
    spawn = f"tt_closer_spawn(g, tt_stepv_{m}, tt_dispose_{m});"
    reached = f"g->state > 0 && g->state <= {yields}"
    deferred = f"if (tt_loop_active && !tt_closing && {reached}) {{ {spawn} return; }} " if later else ""
    return f"{drop_prototype(t)} {{ {frame_type(t)} *g = *p; if (!g) return; *p = NULL; {deferred}tt_dispose_{m}(g); }}"


def box_function(t: AsyncIterT) -> str:
    return f"{box_prototype(t)} {{ {ctype(t)} p = tt_alloc(sizeof({frame_type(t)})); *p = f; return p; }}"


def anext_function(t: AsyncIterT) -> str:
    return f"{anext_prototype(t)} {{ return (tt_Aanext){{*p, tt_stepv_{mangle(t)}}}; }}"


def aclose_function(t: AsyncIterT, owned: list[tuple[int, Type]], yields: int) -> str:
    m = mangle(t)
    abandon = f"static void tt_abandon_{m}(void *p) {{ {frame_type(t)} *g = p; {unstarted(owned)} g->state = {DONE}; }}"
    made = f"{aclose_prototype(t)} {{ return (tt_Aaclose){{*p, tt_stepv_{m}, tt_abandon_{m}, {yields}, false}}; }}"
    return f"{abandon}\n{made}"


def taken_item(t: AsyncIterT, fut: str, dest: str | None) -> list[str]:
    item = f"(({frame_type(t)} *){fut}.g)->item"
    if dest is not None:
        return [f"{dest} = {item};"]
    return [] if is_copy(t.item) else [drop(t.item, f"&{item}")]
