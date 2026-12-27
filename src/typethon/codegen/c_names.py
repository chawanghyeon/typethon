from typethon.middle.callables import called_future
from typethon.middle.function_names import LAMBDA, LOCALS, SUPER
from typethon.middle.types import (
    BOOL,
    FLOAT,
    INT,
    AsyncIterT,
    BoxFnT,
    ClassT,
    ClosureT,
    CoroT,
    DictT,
    DynT,
    EnumT,
    FnT,
    FrozenSetT,
    IterT,
    ListT,
    LitT,
    Mode,
    NamedT,
    NewT,
    OpaqueT,
    OptT,
    Prim,
    SetT,
    TaskT,
    TupleT,
    Type,
    UnionT,
    VarTupleT,
    components,
    embedded,
    refinements,
    show,
)

C_PRIMS = {INT: "int64_t", FLOAT: "double", BOOL: "bool"}
PREFIXES: dict[type, str] = {ListT: "L_", VarTupleT: "Q_", SetT: "S_", FrozenSetT: "Z_", OptT: "O_"}
NAMED: dict[type, str] = {ClassT: "C_", DynT: "V_", EnumT: "E_", NamedT: "N_"}
COMPOSED: dict[type, str] = {TupleT: "T", UnionT: "U", FnT: "F", BoxFnT: "H"}


def part_name(t: Type) -> str:
    if called_future(t) is not None:
        return f"Acall_{part_name(components(t)[0])}"
    return f"Task_{mangle(t.result)}" if isinstance(t, TaskT) else mangle(t)


def signature_names(sig: FnT) -> list[str]:
    given = [part_name(t) if mode is Mode.READ else f"{mode.value}_{part_name(t)}" for t, mode in sig.taken]
    return [*given, part_name(sig.ret)]


def mangle(t: Type) -> str:
    if isinstance(t, ListT | SetT | OptT):
        return PREFIXES[type(t)] + part_name(components(t)[0])
    if isinstance(t, DictT):
        return f"D_{part_name(t.key)}_{part_name(t.value)}"
    if isinstance(t, ClassT | DynT | EnumT | NamedT):
        return NAMED[type(t)] + c_name(t.name)
    if isinstance(t, TupleT | UnionT | FnT | BoxFnT):
        held = t.sig if isinstance(t, BoxFnT) else t
        parts = signature_names(held) if isinstance(held, FnT) else map(part_name, embedded(held))
        return COMPOSED[type(t)] + "".join(f"{len(m)}{m}" for m in parts)
    if isinstance(t, IterT | ClosureT):
        prefix = "Y" if isinstance(t, AsyncIterT) else "G" if isinstance(t, IterT) else "C"
        return prefix + c_function(t.func)[2:]
    return future_name(t) if isinstance(t, CoroT | TaskT) else own_name(t)


def apart_name(t: Type) -> str:
    return f"{mangle(t)}_as_{spelled(show(t))}"


def crossing_name(t: Type) -> str:
    return apart_name(t) if any(isinstance(r, LitT) or r.twin is not None for r in refinements(t)) else mangle(t)


def shown_apart(t: Type) -> bool:
    return any(isinstance(r, NewT) and r.twin is not None for r in refinements(t))


def printed_name(t: Type) -> str:
    return apart_name(t) if shown_apart(t) else mangle(t)


def own_name(t: Prim) -> str:
    return (t.rules.c if isinstance(t, OpaqueT) else "") or t.name


def future_name(t: CoroT | TaskT) -> str:
    if isinstance(t, TaskT):
        return "Task"
    return t.native if t.builtin else ("B" if t.boxed else "A") + c_function(t.func)[2:]


def spelled(text: str) -> str:
    return "".join(c if c.isalnum() else f"_{ord(c):x}" for c in text)


def c_name(name: str) -> str:
    head, _, args = name.partition("[")
    return f"{len(head)}{head}_{spelled(args)}" if args else name


def c_function(name: str) -> str:
    if "(" in name and LOCALS not in name:
        head, _, args = name.partition("(")
        owner, _, method = head.rpartition(".")
        head = f"{len(c_name(owner))}{c_name(owner)}_{method}" if owner else head
        return f"tt_g{len(head)}_{head}_{spelled(args)}"
    if LOCALS in name:
        head, *inner = name.split(LOCALS)
        parts = [f"_0{p.removeprefix(LAMBDA)[1:]}" if p.startswith(LAMBDA) else f"_{len(p)}{p}" for p in inner]
        return "tt_l" + c_function(head)[2:] + "".join(parts)
    owner, _, method = name.rpartition(".")
    owner = c_name(owner)
    method, _, base = method.partition(SUPER)
    if base:
        return f"tt_s{len(owner)}_{owner}{len(base)}_{base}_{method}"
    return f"tt_m{len(owner)}_{owner}_{method}" if owner else f"tt_fn_{name}"


def table_name(cls: str, target: str) -> str:
    return f"tt_vtable_{c_name(cls)}_as_{c_name(target)}"


def ctype(t: Type) -> str:
    if isinstance(t, EnumT):
        return "int64_t"
    if isinstance(t, VarTupleT):
        return ctype(ListT(t.elem))
    if isinstance(t, FrozenSetT):
        return ctype(SetT(t.elem))
    return C_PRIMS.get(t) or "tt_" + mangle(t)


def list_names(t: ListT) -> tuple[str, str, str]:
    return mangle(t), ctype(t), ctype(t.elem)
