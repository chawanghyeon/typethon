from typethon.c_types import ctype, drop, mangle, zero
from typethon.mir import Body, Yield
from typethon.types import IterT, Type

DONE = -1


def suspensions(body: Body) -> list[Yield]:
    return [b.terminator for b in body.blocks if isinstance(b.terminator, Yield)]


def resume_function(t: IterT) -> str:
    return f"tt_resume_{mangle(t)}"


def struct_def(t: IterT, fields: list[str]) -> str:
    return f"struct {ctype(t)} {{ int32_t state; {' '.join(f'{f};' for f in fields)} }};"


def creation(t: IterT, prototype: str, arg_count: int) -> str:
    stored = "".join(f", ._{i} = _{i}" for i in range(1, arg_count + 1))
    return f"{prototype} {{ return ({ctype(t)}){{.state = 0{stored}}}; }}"


def resume_prototype(t: IterT) -> str:
    return f"static {ctype(t.item)} {resume_function(t)}({ctype(t)} *g, bool closing)"


def dispatch(body: Body, item: Type) -> list[str]:
    cases = [
        f"    case {k}: if (closing) goto bb{y.unwind}; goto bb{y.target};" for k, y in enumerate(suspensions(body), 1)
    ]
    return ["    switch (g->state) {", "    case 0: goto bb0;", *cases, f"    default: return {zero(item)};", "    }"]


def drop_function(t: IterT, owned: list[tuple[int, Type]]) -> str:
    unstarted = " ".join(drop(ty, f"&g->_{i}") for i, ty in owned)
    closed = f"tt_suspended kept = tt_close_begin(); (void){resume_function(t)}(g, true); tt_close_end(kept);"
    return (
        f"static void tt_drop_{mangle(t)}({ctype(t)} *g) {{ if (g->state > 0) {{ {closed} }} "
        f"else if (g->state == 0) {{ {unstarted} }} g->state = {DONE}; }}"
    )
