from collections.abc import Set
from itertools import starmap

from typethon.codegen.c_names import c_function, ctype, mangle
from typethon.codegen.values import drop, zero
from typethon.middle.callables import gives_future
from typethon.middle.program import Param, ParamKind, Program
from typethon.middle.types import NONE, BoxFnT, ClosureT, FnT, Mode, Type, is_copy
from typethon.mir.body import Aggregate, Assign, Body

STATIC_REFS = "INT64_C(1) << 60"
ENTERS = [
    "static bool tt_py_enter(Py_ssize_t *entered);",
    "static void tt_py_leave(Py_ssize_t *entered);",
    "static void tt_py_pass(void);",
]


def argument_type(t: Type, mode: Mode = Mode.READ) -> str:
    whole = mode is Mode.OWN or (mode is Mode.READ and is_copy(t))
    return ctype(t) if whole else ctype(t) + " *"


def returned(t: Type) -> str:
    return "void" if t == NONE else ctype(t)


def thunk_name(t: ClosureT, held: bool = False) -> str:
    return ("tt_kthunk_" if held else "tt_thunk_") + mangle(t)


def captured_params(prog: Program, t: ClosureT) -> list[Param]:
    params = [p for p in prog.funcs[t.func].params if p.kind is ParamKind.POSITIONAL]
    return params[: len(params) - len(t.sig.params)]


def captured_types(prog: Program, t: ClosureT) -> list[Type]:
    return [p.type for p in captured_params(prog, t)]


def by_pointer(p: Param) -> bool:
    return p.mode is Mode.INOUT or not is_copy(p.type)


def field_type(p: Param) -> str:
    return ctype(p.type) + " *" if by_pointer(p) else ctype(p.type)


def header_def(t: FnT) -> str:
    params = ", ".join([f"{ctype(t)} *", *starmap(argument_type, t.taken)])
    return f"struct {ctype(t)} {{ {returned(t.ret)} (*call)({params}); }};"


def closure_def(prog: Program, t: ClosureT) -> str:
    fields = "".join(f" {field_type(p)} c{i};" for i, p in enumerate(captured_params(prog, t)))
    return f"struct {ctype(t)} {{ {ctype(t.sig)} head;{fields} }};"


def handed_on(p: Param, mode: Mode, at: str) -> str:
    copied = p.mode is Mode.OWN and mode is not Mode.OWN and not is_copy(p.type)
    return f"tt_copy_{mangle(p.type)}({at})" if copied else at


def captured_arguments(prog: Program, t: ClosureT, held: bool) -> list[str]:
    places = [f"&c->c{i}" if held and by_pointer(p) else f"c->c{i}" for i, p in enumerate(captured_params(prog, t))]
    return [handed_on(p, Mode.READ, at) for p, at in zip(captured_params(prog, t), places, strict=True)]


def left_out(p: Param) -> str:
    by_place = argument_type(p.type, p.mode).endswith("*") and not is_copy(p.type)
    return f"({ctype(p.type)}[]){{{zero(p.type)}}}" if by_place else zero(p.type)


def thunk_arguments(prog: Program, t: ClosureT, held: bool) -> str:
    captured = captured_arguments(prog, t, held)
    own = prog.funcs[t.func].params[len(captured) :]
    given = zip([p for p in own if p.kind is ParamKind.POSITIONAL], t.sig.modes, strict=True)
    passed = [handed_on(p, mode, f"a{i}") for i, (p, mode) in enumerate(given)]
    left = [left_out(p) for p in own if p.kind is not ParamKind.POSITIONAL]
    return ", ".join([*captured, *passed, *left])


def entered(prog: Program, t: ClosureT, body: str) -> str:
    owned = [drop(p, f"&a{i}") for i, (p, mode) in enumerate(t.sig.taken) if mode is Mode.OWN and not is_copy(p)]
    left = "return;" if t.sig.ret == NONE else f"return {zero(t.sig.ret)};"
    refused = f"if (!tt_py_enter(&c->entered)) {{ tt_py_pass(); {' '.join(owned)} {left} }}"
    if t.sig.ret == NONE:
        return f"{refused} {body} tt_py_leave(&c->entered);"
    given = body.replace("return ", f"{ctype(t.sig.ret)} r = ", 1)
    return f"{refused} {given} tt_py_leave(&c->entered); return r;"


def future_made(prog: Program, t: ClosureT, call: str, counted: bool) -> str:
    made = f"tt_new_{mangle(prog.funcs[t.func].ret)}({call})"
    if not counted:
        return f"return {made};"
    kept = f"c->q.refs++; h->owner = c; h->leave = tt_leave_{mangle(BoxFnT(t.sig))};"
    return f"tt_handle *h = {made}; {kept} return h;"


def thunk(prog: Program, t: ClosureT, held: bool = False) -> str:
    captured = captured_params(prog, t)
    params = ", ".join([f"{ctype(t.sig)} *self", *(f"{argument_type(*p)} a{i}" for i, p in enumerate(t.sig.taken))])
    call = f"{c_function(t.func)}({thunk_arguments(prog, t, held)})"
    owner = block_name(t) if held else ctype(t)
    opened = f"{owner} *c = ({owner} *)self; " if captured else "(void)self; "
    body = f"{call};" if t.sig.ret == NONE else f"return {call};"
    if gives_future(t.sig):
        body = future_made(prog, t, call, held and bool(captured))
    elif held and changes_captured(prog, t):
        body = entered(prog, t, body)
    return f"static {returned(t.sig.ret)} {thunk_name(t, held)}({params}) {{ {opened}{body} }}"


def closure_value(t: ClosureT, values: str) -> str:
    return f"(({ctype(t)}){{{{{thunk_name(t)}}}{', ' if values else ''}{values}}})"


def block_type(t: BoxFnT) -> str:
    return "tt_Q" + mangle(t.sig)[1:]


def block_name(t: ClosureT) -> str:
    return "tt_K" + c_function(t.func)[2:]


def make_name(t: ClosureT) -> str:
    return "tt_kmake_" + c_function(t.func)[3:]


def free_name(t: ClosureT) -> str:
    return "tt_kfree_" + c_function(t.func)[3:]


def static_name(t: ClosureT) -> str:
    return "tt_kstatic_" + c_function(t.func)[3:]


def box_value(t: BoxFnT, func: str, values: str) -> str:
    return f"{make_name(ClosureT(func, t.sig))}({values})"


def box_typedefs(t: BoxFnT) -> list[str]:
    return [f"typedef struct {block_type(t)} {block_type(t)};", f"typedef {block_type(t)} *{ctype(t)};"]


def box_def(prog: Program, t: BoxFnT) -> str:
    shown = " void *(*shown)(void *);" if prog.imported else ""
    held = f"{ctype(t.sig)} head; int64_t refs; void (*release)(void *); void *origin;{shown}"
    return f"struct {block_type(t)} {{ {held} }};"


def changes_captured(prog: Program, t: ClosureT) -> bool:
    return prog.imported and any(p.mode is Mode.INOUT for p in captured_params(prog, t))


def block_def(prog: Program, t: ClosureT) -> str:
    fields = "".join(f" {ctype(c)} c{i};" for i, c in enumerate(captured_types(prog, t)))
    fields += " void *given;" if prog.imported and fields else ""
    fields += " Py_ssize_t entered;" if changes_captured(prog, t) else ""
    k = block_name(t)
    return f"typedef struct {k} {k}; struct {k} {{ {block_type(BoxFnT(t.sig))} q;{fields} }};"


def block_release(prog: Program, t: ClosureT) -> str:
    drops = " ".join(drop(c, f"&b->c{i}") for i, c in enumerate(captured_types(prog, t)) if not is_copy(c))
    return f"static void {free_name(t)}(void *p) {{ {block_name(t)} *b = p; {drops} tt_free(b); }}"


def shown_function(t: ClosureT) -> str:
    return "tt_py_shown_" + c_function(t.func)[3:]


def block_make(prog: Program, t: ClosureT, shown: bool) -> str:
    captured = captured_types(prog, t)
    box, k = BoxFnT(t.sig), block_name(t)
    giver = shown_function(t) if shown else "NULL"
    declared = f"static void *{giver}(void *p);\n" if shown else ""
    if not captured:
        rest = f", {giver}" if prog.imported else ""
        shared = f"{{ {{ {{ {thunk_name(t, True)} }}, {STATIC_REFS}, NULL, NULL{rest} }} }}"
        return (
            f"{declared}static {k} {static_name(t)} = {shared};\n"
            f"static {ctype(box)} {make_name(t)}(void) {{ return &{static_name(t)}.q; }}"
        )
    params = ", ".join(f"{ctype(c)} c{i}" for i, c in enumerate(captured))
    sets = " ".join(f"b->c{i} = c{i};" for i in range(len(captured)))
    sets += f" b->q.shown = {giver}; b->given = NULL;" if prog.imported else ""
    sets += " b->entered = 0;" if changes_captured(prog, t) else ""
    return (
        f"{declared}static {ctype(box)} {make_name(t)}({params}) {{ {k} *b = tt_alloc(sizeof *b); "
        f"b->q.head.call = {thunk_name(t, True)}; b->q.refs = 1; b->q.release = {free_name(t)}; "
        f"b->q.origin = NULL; {sets} return &b->q; }}"
    )


def block_functions(prog: Program, t: ClosureT, shown: bool) -> list[str]:
    return [thunk(prog, t, True), block_release(prog, t), block_make(prog, t, shown)]


def box_functions(t: BoxFnT) -> list[str]:
    m, ct, q = mangle(t), ctype(t), block_type(t)
    leave = [f"static void tt_leave_{m}(void *p) {{ {ct} q = p; tt_drop_{m}(&q); }}"] if gives_future(t) else []
    return [
        *leave,
        f"static void tt_drop_{m}({ct} *p) {{ {q} *q = *p; if (q && --q->refs == 0) q->release(q); }}",
        f"static {ct} tt_copy_{m}({ct} *p) {{ if (*p) (*p)->refs++; return *p; }}",
        f"static bool tt_eq_{m}({ct} *a, {ct} *b) {{ "
        "return *a == *b || (*a && *b && (*a)->origin && (*b)->origin && "
        "tt_same_origin((*a)->origin, (*b)->origin)); }",
    ]


def boxed_closures(bodies: list[Body]) -> list[ClosureT]:
    found = (
        ClosureT(s.rvalue.func, s.rvalue.ty.sig)
        for body in bodies
        for block in body.blocks
        for s in block.statements
        if isinstance(s, Assign)
        and isinstance(s.rvalue, Aggregate)
        and isinstance(s.rvalue.ty, BoxFnT)
        and s.rvalue.func is not None
    )
    return list(dict.fromkeys(found))


def function_types(bodies: list[Body], fns: list[BoxFnT]) -> tuple[list[FnT], list[ClosureT]]:
    found = dict.fromkeys(decl.ty for body in bodies for decl in body.locals)
    closures = [t for t in found if isinstance(t, ClosureT)]
    headers = dict.fromkeys(
        [*(t for t in found if isinstance(t, FnT)), *(c.sig for c in closures), *(f.sig for f in fns)]
    )
    return list(headers), closures


def function_structs(prog: Program, bodies: list[Body], fns: list[BoxFnT]) -> tuple[list[Type], list[str]]:
    headers, closures = function_types(bodies, fns)
    blocks = boxed_closures(bodies)
    types: list[Type] = [*headers, *closures]
    defs = [*map(header_def, headers), *(closure_def(prog, t) for t in closures)]
    return types, [*defs, *(box_def(prog, t) for t in fns), *(block_def(prog, t) for t in blocks)]


def thunks(prog: Program, bodies: list[Body], fns: list[BoxFnT]) -> list[str]:
    return [thunk(prog, t) for t in function_types(bodies, fns)[1]]


def boxes(prog: Program, bodies: list[Body], shown: Set[ClosureT]) -> list[str]:
    made = boxed_closures(bodies)
    heads = ENTERS if any(changes_captured(prog, t) for t in made) else []
    return [*heads, *(line for t in made for line in block_functions(prog, t, t in shown))]
