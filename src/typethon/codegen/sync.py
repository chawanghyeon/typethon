from typethon.codegen.c_types import ctype, drop, mangle
from typethon.codegen.sqlite import operand_type
from typethon.middle.program import Extern, Program
from typethon.middle.types import Fields, ListT, Type, is_copy
from typethon.mir.body import Body, Call, Operand

PUSH = "tt_sync_push"
POP = "tt_sync_pop"


def item_type(name: str, types: list[Type]) -> Type:
    held = types[1]
    if name == POP:
        assert isinstance(held, ListT)
        return held.elem
    return held


def extern_name(name: str, types: list[Type]) -> str:
    if name not in (PUSH, POP):
        return name
    return f"{name}_{mangle(item_type(name, types))}"


def item_functions(name: str, t: Type) -> list[str]:
    m, ct = mangle(t), ctype(t)
    if name == POP:
        head = f"static {ct} {POP}_{m}(tt_sync *h, const void *witness, int line)"
        return [f"{head} {{ return *({ct} *)tt_sync_take(h->obj); }}"]
    dropped = "NULL" if is_copy(t) else f"{PUSH}_drop_{m}"
    release = [] if is_copy(t) else [f"static void {dropped}(void *p) {{ {drop(t, f'({ct} *)p')} }}"]
    slot = f"*({ct} *)tt_sync_slot(h->obj, sizeof({ct}), {dropped}) = v;"
    return [*release, f"static void {PUSH}_{m}(tt_sync *h, {ct} v, int line) {{ {slot} }}"]


def call_types(body: Body, args: tuple[Operand, ...], fields: Fields) -> list[Type]:
    return [operand_type(body, a, fields) for a in args]


def sync_functions(prog: Program, bodies: list[Body]) -> list[str]:
    fields = prog.fields()
    found: dict[str, None] = {}
    for body in bodies:
        for block in body.blocks:
            term = block.terminator
            if isinstance(term, Call) and isinstance(term.callee, Extern) and term.callee.name in (PUSH, POP):
                t = item_type(term.callee.name, call_types(body, term.args, fields))
                found.update(dict.fromkeys(item_functions(term.callee.name, t)))
    return list(found)
