from typethon.c_types import ctype, mangle, zero
from typethon.coroutines import closed, unstarted
from typethon.mir import Body, Yield
from typethon.types import IterT, Type

DONE = -1


def suspensions(body: Body) -> list[Yield]:
    return [b.terminator for b in body.blocks if isinstance(b.terminator, Yield)]


def resume_function(t: IterT) -> str:
    return f"tt_resume_{mangle(t)}"


def resume_prototype(t: IterT) -> str:
    return f"static {ctype(t.item)} {resume_function(t)}({ctype(t)} *g, bool closing)"


def yield_case(k: int, y: Yield) -> str:
    return f"    case {k}: if (closing) goto bb{y.unwind}; goto bb{y.target};"


def yield_state(body: Body, term: Yield) -> int:
    return suspensions(body).index(term) + 1


def dispatch(body: Body, item: Type) -> list[str]:
    cases = [yield_case(k, y) for k, y in enumerate(suspensions(body), 1)]
    return ["    switch (g->state) {", "    case 0: goto bb0;", *cases, f"    default: return {zero(item)};", "    }"]


def drop_function(t: IterT, owned: list[tuple[int, Type]]) -> str:
    close = closed(f"{resume_function(t)}(g, true)")
    return (
        f"static void tt_drop_{mangle(t)}({ctype(t)} *g) {{ if (g->state > 0) {{ {close} }} "
        f"else if (g->state == 0) {{ {unstarted(owned)} }} g->state = {DONE}; }}"
    )
