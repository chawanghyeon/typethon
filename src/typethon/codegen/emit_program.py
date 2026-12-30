from collections.abc import Mapping, Set
from dataclasses import dataclass
from functools import partial

from typethon.codegen.c_definitions import prototype, used_definitions
from typethon.codegen.c_names import c_function, ctype, mangle, shown_apart
from typethon.codegen.callables import box_functions, box_typedefs, boxes, function_structs, thunks
from typethon.codegen.class_numbers import number_functions
from typethon.codegen.classes import class_functions
from typethon.codegen.codec_tables import named_codecs
from typethon.codegen.comparisons import class_equality, equality_functions, order_functions, user_less
from typethon.codegen.containers import collect_containers, mentioned, used_types
from typethon.codegen.dicts import dict_functions
from typethon.codegen.emit_frames import FrameEmitter, emitter, frame_structs
from typethon.codegen.emit_func import FuncEmitter, Literals, value_name
from typethon.codegen.enums import enum_functions
from typethon.codegen.error_codes import exception_code
from typethon.codegen.exceptions import TRACKED, exception_functions
from typethon.codegen.folds import FOLD_DEFS
from typethon.codegen.headers import ASYNC, OWN_LOOP, RUNTIME, CProgram, Included, header
from typethon.codegen.keys import key_functions, raised_apart
from typethon.codegen.lists import list_functions
from typethon.codegen.optionals import opt_functions
from typethon.codegen.sets import set_functions, shared_functions
from typethon.codegen.shown import shown_as, shown_functions
from typethon.codegen.structs import is_boxed, struct_def, struct_order
from typethon.codegen.traces import Sites
from typethon.codegen.tuples import tuple_functions
from typethon.codegen.unicode import definitions
from typethon.codegen.unions import union_functions
from typethon.codegen.values import drop, zero
from typethon.codegen.vtables import vtable_functions, vtable_types
from typethon.diagnostics.errors import span_of
from typethon.middle.callables import called_future
from typethon.middle.exceptions import ancestors
from typethon.middle.function_names import INIT, WRITTEN_AS, starts
from typethon.middle.intrinsic import Intrinsic
from typethon.middle.library import Emitted, Header, Libraries, Support
from typethon.middle.program import DerivedFn, Extern, Program
from typethon.middle.special import method_of
from typethon.middle.types import (
    BYTES,
    EXCEPTION,
    STR,
    ClassT,
    ClosureT,
    CoroT,
    DictT,
    FrozenSetT,
    Kind,
    ListT,
    OptT,
    SetT,
    TupleT,
    Type,
    UnionT,
    VarTupleT,
    printable,
)
from typethon.middle.version import PYTHON
from typethon.mir.body import (
    Body,
    Call,
    Catch,
    LocalDecl,
)
from typethon.syntax.astutil import of_compiler

CHANGING = ("tt_literals", "tt_site_at")

MAIN = """int main(PARAMETERS) {
    char top;
    tt_runtime_init(&top);
    RUN
    tt_out_flush();
    tt_trace_raised();
    tt_forget_raised();
    tt_check_allocs();
    if (tt_unwinding) tt_end_raised();
    return 0;
}"""


def run_main(prog: Program, libraries: Libraries, sites: Sites) -> str:
    main = prog.funcs.get("main")
    call = "tt_fn_main();" if main is not None else ""
    freed = " tt_handles_free_all();" if any(f.asynchronous for f in prog.funcs.values()) else ""
    if main is not None and isinstance(main.ret, CoroT):
        call = f"tt_run_{mangle(main.ret)}(tt_fn_main());"
    if main is not None and prog.guard is not None and WRITTEN_AS not in vars(main.node):
        call += f" if (tt_unwinding) {{ {sites.passed(INIT, span_of(prog.guard))}}}"
    if INIT not in prog.funcs:
        return call + freed
    last = "".join(f" tt_run_at_exit({c_function(name)});" for name in libraries.runs_last if name in prog.funcs)
    run = f"{call} tt_settle_raised();{last} tt_drop_values();"
    return f"{c_function(INIT)}(); if (!tt_unwinding) {{ {run} }}{freed}"


def main_function(prog: Program, bodies: list[Body], libraries: Libraries, sites: Sites) -> list[str]:
    served = libraries.entry(prog) or []
    if served and prog.guard is None:
        return served
    derived = {c.callee.name for c in calls_of(bodies) if isinstance(c.callee, DerivedFn)}
    first = [call for name, call in libraries.main_calls.items() if name in derived]
    main = MAIN.replace("PARAMETERS", "int argc, char **argv" if first else "void")
    listens = ["tt_interrupts_on();"] if prog.interruptible else []
    return [*served, main.replace("RUN", "\n    ".join([*first, *listens, run_main(prog, libraries, sites)]))]


def ended(prog: Program, value: LocalDecl) -> str:
    place = value_name(value.name)
    if value.text not in prog.emptied:
        return drop(value.ty, "&" + place)
    taken = f"{ctype(value.ty)} last = {place}; {place} = {zero(value.ty)};"
    return f"{{ {taken} {drop(value.ty, '&last')} }}"


def module_values(prog: Program, bodies: list[Body]) -> list[str]:
    built = [body for body in bodies if starts(body.name)]
    if not built:
        return []
    given = prog.bundle.given
    every = [(body.name, d) for body in built for d in body.locals if d.kind is Kind.GLOBAL]
    held = [d for name, d in every if name not in given or d.name in given[name]]
    statics = [f"static {ctype(d.ty)} {value_name(d.name)};" for d in held]
    last_first = sorted(reversed(held), key=lambda d: prog.ending.get(d.text, 0))
    released = " ".join(ended(prog, d) for d in last_first if d.owns_heap)
    return [*statics, f"static void tt_drop_values(void) {{ {released} }}"]


def pow10_table() -> str:
    rows = []
    for k in range(-324, 293):
        num, den = (10**-k, 1) if k <= 0 else (1, 10**k)
        shift = ((-k * 913124641741) >> 38) - 125
        g = (num << max(-shift, 0)) // (den << max(shift, 0)) + 1
        rows.append(f"{{{g >> 63}ULL, {g & (2**63 - 1)}ULL}}")
    return f"static const uint64_t tt_pow10[{len(rows)}][2] = {{{', '.join(rows)}}};"


def runtime() -> list[str]:
    out = [header(name) for name in RUNTIME]
    out.insert(RUNTIME.index("objects/format.h"), pow10_table())
    return [f"#define TT_PYTHON {PYTHON}", *out]


def calls_of(bodies: list[Body]) -> list[Call]:
    return [b.terminator for body in bodies for b in body.blocks if isinstance(b.terminator, Call)]


def needed_files(prog: Program, bodies: list[Body], emitters: list[FuncEmitter], libraries: Libraries) -> list[str]:
    named = [libraries.type_headers.get(t, ()) for t in used_types(prog, bodies, mentioned)]
    return [file for files in (*named, *(e.includes for e in emitters)) for file in files]


def early_headers(prog: Program, support: Support, bodies: list[Body]) -> list[Header]:
    headers = [*support.headers, *(part for part in support.parts if isinstance(part, Header))]
    waits = any(h.on_loop for h in headers) or any(f.asynchronous for f in prog.funcs.values())
    waits = waits or any(map(called_future, used_types(prog, bodies, mentioned)))
    before, after = ([h for h in support.headers if h.on_loop is on_loop] for on_loop in (False, True))
    loop = (*ASYNC, *(() if prog.hosted else (OWN_LOOP,))) if waits else ()
    return [*named_codecs(calls_of(bodies)), *before, *map(Header, loop), *after]


def user_equal(prog: Program) -> frozenset[str]:
    return frozenset(name for name in prog.classes if method_of(prog.funcs, name, "__eq__") is not None)


def tracking(bodies: list[Body]) -> list[str]:
    read = any(isinstance(c.callee, Intrinsic) and c.callee in TRACKED for c in calls_of(bodies))
    tracked = read or any(isinstance(c.callee, Catch) for c in calls_of(bodies))
    return ["#define TT_TRACK_CONTEXT 1"] if tracked else []


def user_families(prog: Program) -> list[str]:
    lines = {n: ancestors(n, prog.exceptions) for n in prog.exceptions}
    families = {
        "TT_USER_BASE_ONLY": [n for n, line in lines.items() if "Exception" not in line],
        "TT_USER_EXIT": [n for n, line in lines.items() if "SystemExit" in line],
        "TT_USER_QUIT": [n for n, line in lines.items() if "KeyboardInterrupt" in line],
    }
    tests = {macro: [f"(error) == {exception_code(prog, n)}" for n in names] for macro, names in families.items()}
    return [f"#define {macro}(error) ({' || '.join(test)})" for macro, test in tests.items() if test]


def library_support(
    prog: Program, bodies: Mapping[str, Body], emitters: list[FuncEmitter], libraries: Libraries
) -> Support:
    every = list(bodies.values())
    called = {c.callee.name for c in calls_of(every) if isinstance(c.callee, Extern)}
    asked = [ask for e in emitters for ask in e.asked]

    def lent(function: str, argument: int) -> bool:
        return bodies[function].locals[argument].ref is not None

    emitted = Emitted(prog, prog.funcs, called, asked, lent)
    return libraries.support(emitted, needed_files(prog, every, emitters, libraries))


def derived_functions(emitters: list[FuncEmitter]) -> list[str]:
    return list(dict.fromkeys(text for e in emitters for text in e.derived))


def late_functions(emitters: list[FuncEmitter]) -> list[str]:
    return list(dict.fromkeys(text for e in emitters for text in e.late))


def functions_of(prog: Program, t: Type) -> list[str]:
    if isinstance(t, ListT):
        return list_functions(t)
    if isinstance(t, DictT):
        return dict_functions(t)
    if isinstance(t, SetT):
        return set_functions(t)
    if isinstance(t, OptT):
        return opt_functions(t, is_boxed(t, prog.boxed()))
    if isinstance(t, UnionT):
        return union_functions(t, prog.boxed())
    return tuple_functions(t, prog) if isinstance(t, TupleT) else []


def of_library(prog: Program, body: Body) -> bool:
    return body.name in prog.funcs and of_compiler(prog.funcs[body.name].node)


def emitted(prog: Program, emitters: list[FuncEmitter]) -> list[str]:
    library_first = sorted(emitters, key=lambda e: not of_library(prog, e.body))
    texts = {e.body.name: e.run() for e in library_first}
    return [texts[e.body.name] for e in emitters]


def written_names(prog: Program, bodies: list[Body]) -> frozenset[str]:
    functions = (c_function(body.name) for body in bodies if not of_library(prog, body))
    classes = (ctype(ClassT(name)) for name, c in prog.classes.items() if not of_compiler(c.node))
    return frozenset(("main", *functions, *classes))


@dataclass(frozen=True)
class Glue:
    lines: list[str]
    guards: dict[str, str]
    lent: dict[int, str]
    shown: Set[ClosureT] = frozenset()


def generate(prog: Program, bodies: list[Body], libraries: Libraries, glue: Glue | None = None) -> CProgram:
    out: list[str] = []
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
    out += [*(line for t in found.fns for line in box_typedefs(t)), *vt_typedefs]
    out += [f"struct {ctype(t)} {{ {ctype(t.elem)} *data; int64_t len; int64_t cap; }};" for t in plain]
    out += vt_structs + [struct_def(prog, t) for t in values] + fn_structs
    lesser, equal = user_less(prog), user_equal(prog)
    helpers = [exception_functions(prog), class_functions(prog), number_functions(prog)]
    helpers += [list_functions(t, equal, lesser) for t in lists]
    helpers += [
        vtable_functions(prog, named),
        *(dict_functions(t, equal) for t in dicts),
        *(set_functions(t, equal) for t in sets),
        shared_functions() if sets else [],
    ]
    boxed = prog.boxed()
    helpers += [
        *(opt_functions(t, is_boxed(t, boxed)) for t in opts),
        *map(key_functions, found.records),
        *(tuple_functions(t, prog) for t in tuples),
        *(order_functions(t, equal, lesser) for t in [*lists, *tuples]),
        *map(box_functions, found.fns),
    ]
    helpers += [*(union_functions(t, boxed) for t in found.unions), FOLD_DEFS]
    enums = [e.type() for e in prog.enums.values()]
    visible = [STR, BYTES, EXCEPTION, *enums, *found.records, *lists, *values, *frozens]
    helpers += [shown_functions(t) for t in visible if printable(t) and not shown_apart(t)]
    helpers += [shown_as(t, functions_of(prog, t)) for t in found.apart if printable(t)]
    helpers += [raised_apart(t, functions_of(prog, t)) for t in found.apart]
    helpers += [enum_functions(e, prog.class_names.get(e.name, e.name)) for e in prog.enums.values()]
    wrapped = class_equality(prog)
    helpers += [equality_functions(t, prog, wrapped, equal) for t in [*values, *lists, *frozens]]
    literals = Literals(prog.renames)
    emitters = [emitter(prog, body, literals, libraries) for body in bodies]
    held = glue or Glue([], {}, {})
    for e in emitters:
        e.inside, e.lending = e.body.name in held.guards, held.lent
    out += frame_structs([e for e in emitters if isinstance(e, FrameEmitter)])
    functions, support = emitted(prog, emitters), library_support(prog, named, emitters, libraries)
    included = Included(partial(exception_code, prog))
    top = [
        *tracking(bodies),
        *user_families(prog),
        *runtime(),
        *included.texts(early_headers(prog, support, bodies)),
    ]
    models = [*included.texts(support.parts), *derived_functions(emitters)]
    unicode = definitions(included.unicode().union(support.unicode, *(e.unicode for e in emitters)))
    helpers += [list(dict.fromkeys(text for e in emitters for text in e.helpers))]
    tail = (
        main_function(prog, bodies, libraries, literals.sites)
        if glue is None
        else [*glue.lines, *late_functions(emitters)]
    )
    guarded = [e.guarded(held.guards[e.body.name]) for e in emitters if e.inside]
    statics = module_values(prog, bodies)
    closures = [*thunks(prog, bodies, found.fns), *boxes(prog, bodies, held.shown)]
    defs = used_definitions(
        [d for type_defs in helpers for d in type_defs],
        [*top, *out, *unicode, *statics, *models, *functions, *closures, *tail],
    )
    out += map(prototype, defs)
    out += [line for e in emitters for line in e.declarations()]
    out += closures
    out += [
        *defs,
        *unicode,
        *statics,
        *models,
        *functions,
        *tail,
        *guarded,
        *literals.sites.definitions(prog, libraries.error_homes),
    ]
    text = "\n".join([literals.definition(), *top, *out]) + "\n"
    return CProgram(text, included.link(), written_names(prog, bodies), CHANGING)
