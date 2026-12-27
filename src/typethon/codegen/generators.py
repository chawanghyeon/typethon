from typethon.codegen.c_names import ctype, mangle
from typethon.codegen.coroutines import closed, entered
from typethon.codegen.values import drop, zero
from typethon.middle.types import NONE, IterT, Type, is_copy
from typethon.mir.body import Body, Yield

DONE = -1
RETURNED = -2


def suspensions(body: Body) -> list[Yield]:
    return [b.terminator for b in body.blocks if isinstance(b.terminator, Yield)]


def resume_function(t: IterT) -> str:
    return f"tt_resume_{mangle(t)}"


def resume_prototype(t: IterT) -> str:
    return f"static {ctype(t.item)} {resume_function(t)}({ctype(t)} *g, int closing)"


def yield_case(k: int, y: Yield, received: str = "") -> str:
    given, left = (
        ("given = tt_raised.error == TT_GENERATOR_EXIT ? 1 : 2; ", y.target) if y.delegated else ("", y.unwind)
    )
    return entered(k, f"{{ {received}{given}closing &= 1; goto bb{left}; }}", f"goto bb{y.target};")


def yield_state(body: Body, term: Yield) -> int:
    return suspensions(body).index(term) + 1


def frame_type(t: IterT) -> str:
    return f"tt_F{mangle(t)}"


def locals_of(boxed: bool) -> str:
    return "g->frame->_" if boxed else "g->_"


def handle_def(t: IterT) -> str:
    result = "" if t.result == NONE else f" {ctype(t.result)} _0;"
    return f"struct {ctype(t)} {{ int32_t state;{result} TT_PARKED struct {frame_type(t)} *frame; }};"


def frame_def(t: IterT, fields: list[str]) -> str:
    return f"struct {frame_type(t)} {{ {' '.join(f'{f};' for f in fields)} }};"


def boxed_creation(t: IterT, prototype: str, arg_count: int) -> str:
    frame = frame_type(t)
    stored = " ".join(f"g.frame->_{i} = _{i};" for i in range(1, arg_count + 1))
    made = f"{ctype(t)} g = {{.state = 0, .frame = tt_alloc(sizeof(struct {frame}))}};"
    return f"{prototype} {{ {made} memset(g.frame, 0, sizeof(struct {frame})); {stored} return g; }}"


def release(boxed: bool) -> str:
    return "tt_free(g->frame); g->frame = NULL; " if boxed else ""


def forgotten(t: IterT) -> str:
    if t.result == NONE:
        return ""
    dropped = "" if is_copy(t.result) else f"{drop(t.result, '&g->_0')} "
    return f"if (g->state == {RETURNED}) {{ {dropped}g->state = {DONE}; }} "


def dispatch(body: Body, t: IterT) -> list[str]:
    cases = [yield_case(k, y, "TT_GIVEN(closing) ") for k, y in enumerate(suspensions(body), 1)]
    ended = f"    default: {forgotten(t)}return {zero(t.item)};"
    given = ["    int given = 0;"] if any(y.delegated for y in suspensions(body)) else []
    return ["    TT_ENTER", *given, "    switch (g->state) {", "    case 0: goto bb0;", *cases, ended, "    }"]


def drop_function(t: IterT, owned: list[tuple[int, Type]], boxed: bool) -> str:
    close = closed(f"{resume_function(t)}(g, true)")
    unstarted = " ".join(drop(ty, f"&{locals_of(boxed)}{i}") for i, ty in owned)
    never = f"g->state == 0{' && g->frame' if boxed else ''}"
    return (
        f"static void tt_drop_{mangle(t)}({ctype(t)} *g) {{ if (g->state > 0) {{ {close} }} "
        f"else if ({never}) {{ {unstarted} {release(boxed)}}} {forgotten(t)}g->state = {DONE}; }}"
    )
