from collections.abc import Mapping
from functools import partial

from typethon.codegen.c_types import (
    FOLD_DEFS,
    c_function,
    class_equality,
    class_functions,
    collect_containers,
    ctype,
    drop,
    equality_functions,
    exception_code,
    is_boxed,
    key_functions,
    list_functions,
    mangle,
    opt_functions,
    order_functions,
    prototype,
    shown_functions,
    struct_def,
    struct_order,
    tuple_functions,
    union_functions,
    used_definitions,
    user_less,
)
from typethon.codegen.callables import box_functions, box_typedefs, boxes, function_structs, thunks
from typethon.codegen.dicts import dict_functions
from typethon.codegen.emit_frames import FrameEmitter, emitter, frame_structs
from typethon.codegen.emit_func import FuncEmitter, Literals, value_name
from typethon.codegen.enums import enum_functions
from typethon.codegen.exceptions import TRACKED, exception_functions
from typethon.codegen.headers import (
    ASYNC,
    CHILDREN,
    LISTEN,
    LOOP_SIGNALS,
    RUNTIME,
    SIGNALS,
    STREAMS,
    SYNC,
    header,
)
from typethon.codegen.sets import set_functions, shared_functions
from typethon.codegen.unicode import definitions
from typethon.codegen.vtables import vtable_functions, vtable_instances, vtable_types
from typethon.middle.library import Emitted, Libraries, Support
from typethon.middle.program import INIT, Extern, Intrinsic, Program
from typethon.middle.special import method_of
from typethon.middle.types import (
    BYTES,
    EXCEPTION,
    STR,
    SYNC_PREFIX,
    ClassT,
    CoroT,
    EnumT,
    FrozenSetT,
    Kind,
    Type,
    VarTupleT,
    components,
    printable,
)
from typethon.middle.version import PYTHON
from typethon.mir.body import (
    Body,
    Call,
)

MAIN = """int main(void) {
    char top;
    tt_runtime_init(&top);
    RUN
    tt_out_flush();
    tt_forget_raised();
    tt_check_allocs();
    if (tt_unwinding) tt_report();
    return 0;
}"""


ARGUMENTS = "tt_args_values"
SYSTEM_MAIN = MAIN.replace("int main(void)", "int main(int argc, char **argv)").replace(
    "tt_runtime_init(&top);", "tt_runtime_init(&top);\n    tt_args_set(argc, argv);"
)


def run_main(prog: Program) -> str:
    main = prog.funcs.get("main")
    call, freed = "tt_fn_main();" if main is not None else "", ""
    if main is not None and isinstance(main.ret, CoroT):
        call = f"tt_run_{mangle(main.ret)}(tt_fn_main());"
        freed = " tt_handles_free_all();"
    if INIT not in prog.funcs:
        return call + freed
    return f"{c_function(INIT)}(); if (!tt_unwinding) {{ {call} tt_settle_raised(); tt_drop_values(); }}{freed}"


def main_function(prog: Program, functions: list[str], libraries: Libraries) -> list[str]:
    served = libraries.entry(prog)
    if served is not None:
        return served
    main = SYSTEM_MAIN if any(ARGUMENTS in text for text in functions) else MAIN
    return [main.replace("RUN", run_main(prog))]


def module_values(init: Body | None) -> list[str]:
    if init is None:
        return []
    held = [d for d in init.locals if d.kind is Kind.GLOBAL]
    statics = [f"static {ctype(d.ty)} {value_name(d.name)};" for d in held]
    released = " ".join(drop(d.ty, "&" + value_name(d.name)) for d in reversed(held) if d.owns_heap)
    return [*statics, f"static void tt_drop_values(void) {{ {released} }}"]


def pow10_table() -> str:
    rows = []
    for k in range(-324, 293):
        num, den = (10**-k, 1) if k <= 0 else (1, 10**k)
        shift = ((-k * 913124641741) >> 38) - 125
        g = (num << max(-shift, 0)) // (den << max(shift, 0)) + 1
        rows.append(f"{{{g >> 63}ULL, {g & (2**63 - 1)}ULL}}")
    return f"static const uint64_t tt_pow10[{len(rows)}][2] = {{{', '.join(rows)}}};"


def assembled(definitions: list[str], functions: list[str], libraries: Libraries, includes: list[str]) -> str:
    text = "\n".join([*definitions, *functions])
    native = [header(name) for name in [*libraries.headers(text), *includes]]
    at = definitions.index(header(RUNTIME[-1])) + 1
    definitions[at:at] = [part for part in native if part not in definitions]
    return "\n".join([*definitions, *functions]) + "\n"


def runtime() -> list[str]:
    out = [header(name) for name in RUNTIME]
    out.insert(RUNTIME.index("objects/format.h"), pow10_table())
    return [f"#define TT_PYTHON {PYTHON}", *out]


def calls_of(bodies: list[Body]) -> list[Call]:
    return [b.terminator for body in bodies for b in body.blocks if isinstance(b.terminator, Call)]


PREFIXED = {
    SIGNALS: ("tt_signal_",),
    STREAMS: ("tt_wire_", "tt_server_", "tt_child_"),
    LISTEN: ("tt_server_",),
    LOOP_SIGNALS: ("tt_heard_",),
    CHILDREN: ("tt_child_",),
}
ON_LOOP = (STREAMS, LISTEN, LOOP_SIGNALS, CHILDREN)


def names_c(call: Call, prefixes: tuple[str, ...]) -> bool:
    return isinstance(call.callee, Extern) and call.callee.name.startswith(prefixes)


def calls_any(bodies: list[Body], *prefixes: str) -> bool:
    return any(names_c(c, prefixes) for c in calls_of(bodies))


def optional_headers(prog: Program, bodies: list[Body]) -> list[str]:
    syncs = any(name.startswith(SYNC_PREFIX) for name in prog.classes)
    waits = syncs or any(f.asynchronous for f in prog.funcs.values())
    called = [(name, calls_any(bodies, *prefixes)) for name, prefixes in PREFIXED.items()]
    before = [name for name, wanted in called if wanted and name not in ON_LOOP]
    after = [name for name, wanted in called if wanted and name in ON_LOOP]
    return [*before, *(ASYNC if waits else []), *([SYNC] if syncs else []), *after]


def user_equal(prog: Program) -> frozenset[str]:
    return frozenset(name for name in prog.classes if method_of(prog.funcs, name, "__eq__") is not None)


def tracking(bodies: list[Body]) -> str:
    tracked = any(isinstance(c.callee, Intrinsic) and c.callee in TRACKED for c in calls_of(bodies))
    return "#define TT_TRACK_CONTEXT 1\n" if tracked else ""


def shows_repr(prog: Program, shown: list[Type]) -> bool:
    held = [*shown, *(t for f in prog.fields().values() for t in f.values())]
    return STR in held or EXCEPTION in held


def library_support(
    prog: Program, bodies: Mapping[str, Body], emitters: list[FuncEmitter], text: str, libraries: Libraries
) -> Support:
    waits = any(f.asynchronous for f in prog.funcs.values())
    asked = [ask for e in emitters for ask in e.asked]

    def lent(function: str, argument: int) -> bool:
        return bodies[function].locals[argument].ref is not None

    emitted = Emitted(prog, text, prog.funcs, waits, prog.serves, asked, lent)
    return libraries.support(emitted, prog.kept)


def included(emitters: list[FuncEmitter]) -> list[str]:
    return list(dict.fromkeys(name for e in emitters for name in e.includes))


def derived_functions(emitters: list[FuncEmitter]) -> list[str]:
    return list(dict.fromkeys(text for e in emitters for text in e.derived))


def generate(prog: Program, bodies: list[Body], libraries: Libraries, glue: list[str] | None = None) -> str:
    out = [
        *runtime(),
        *libraries.runtime(prog.kept, partial(exception_code, prog)),
        *map(header, optional_headers(prog, bodies)),
    ]
    out[0] = tracking(bodies) + out[0]
    found = collect_containers(prog, bodies)
    lists, dicts, sets, opts, tuples = found.lists, found.dicts, found.sets, found.opts, found.tuples
    frozens = [t for t in sets if isinstance(t, FrozenSetT)]
    roots: list[Type] = [
        *(ClassT(name) for name in prog.class_order),
        *dicts,
        *(t for t in sets if t not in frozens),
        *opts,
        *tuples,
        *found.unions,
    ]
    values = struct_order(prog, roots)
    named = {body.name: body for body in bodies}
    vt_typedefs, vt_structs = vtable_types(prog, named)
    plain = [t for t in lists if not isinstance(t, VarTupleT)]
    fn_types, fn_structs = function_structs(prog, bodies, found.fns)
    out += [f"typedef struct {ctype(t)} {ctype(t)};" for t in [*plain, *values, *fn_types]]
    out += [line for t in found.fns for line in box_typedefs(t)]
    out += vt_typedefs
    out += [f"struct {ctype(t)} {{ {ctype(t.elem)} *data; int64_t len; int64_t cap; }};" for t in plain]
    out += vt_structs + [struct_def(prog, t) for t in values] + fn_structs
    lesser, equal = user_less(prog), user_equal(prog)
    helpers = [exception_functions(prog), class_functions(prog), *(list_functions(t, equal, lesser) for t in lists)]
    helpers += [
        vtable_functions(prog, named),
        *map(dict_functions, dicts),
        *map(set_functions, sets),
        shared_functions() if sets else [],
    ]
    boxed = prog.boxed()
    helpers += [
        *(opt_functions(t, is_boxed(t, boxed)) for t in opts),
        *map(key_functions, found.records),
        *map(tuple_functions, tuples),
        *map(order_functions, [*lists, *tuples]),
        *map(box_functions, found.fns),
    ]
    helpers += [*map(union_functions, found.unions), FOLD_DEFS]
    enums = [EnumT(name) for name in prog.enums]
    visible = [STR, BYTES, EXCEPTION, *enums, *found.records, *lists, *values, *frozens]
    helpers += [shown_functions(t) for t in visible if printable(t)]
    helpers += [enum_functions(e) for e in prog.enums.values()]
    wrapped = class_equality(prog)
    helpers += [equality_functions(t, prog.compared(), wrapped) for t in [*values, *lists, *frozens]]
    literals = Literals()
    emitters = [emitter(prog, body, literals, libraries) for body in bodies]
    out += frame_structs([e for e in emitters if isinstance(e, FrameEmitter)])
    functions = [e.run() for e in emitters]
    shown = [item for t in [*lists, *dicts, *sets, *opts, *tuples, *found.unions] for item in components(t)]
    support = library_support(prog, named, emitters, "\n".join(functions), libraries)
    reprs = support.unicode | ({"repr"} if shows_repr(prog, shown) or sets else set())
    models = [*support.parts, *derived_functions(emitters)]
    unicode = definitions(set().union(reprs, {"repr"} if models else (), *(e.unicode for e in emitters)))
    helpers += [list(dict.fromkeys(text for e in emitters for text in e.helpers))]
    init = named.get(INIT)
    tail = main_function(prog, models, libraries) if glue is None else glue
    statics = module_values(init)
    instances = vtable_instances(prog)
    closures = boxes(prog, bodies)
    defs = used_definitions(
        [d for type_defs in helpers for d in type_defs],
        [*out, "\n".join(instances), *unicode, *statics, *models, *functions, *closures, *tail],
    )
    out += map(prototype, defs)
    out += [line for e in emitters for line in e.declarations()]
    out += [*thunks(prog, bodies, found.fns), *closures]
    out += [*instances, *defs, *unicode, *statics, *models]
    return assembled([literals.definition(), *out], [*functions, *tail], libraries, included(emitters))
