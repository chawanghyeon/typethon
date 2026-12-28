from typethon.codegen.c_names import c_function, c_name, table_name
from typethon.codegen.comparisons import same_or_equal, user_equality
from typethon.codegen.shown import shown_functions
from typethon.codegen.values import declared_type
from typethon.middle.program import Func, Program
from typethon.middle.special import ancestry, method_of
from typethon.middle.types import NONE, DynT
from typethon.mir.body import Body

HEAD = (
    "struct tt_vt { int64_t cls; int64_t size; void (*drop)(void *); void (*copy)(void *, void *); "
    "void (*repr)(void *); void (*str)(void *); bool (*eq)(void *, void *); const char *name; int64_t name_len; };"
)


def open_order(prog: Program) -> list[str]:
    return sorted(prog.open_classes(), key=lambda name: len(prog.chain(name)))


def slots(prog: Program, name: str) -> list[Func]:
    return [f for f in prog.funcs.values() if f.owner == name and f.dispatchable]


def parameters(body: Body) -> list[str]:
    return [declared_type(d) for d in body.locals[2 : body.arg_count + 1]]


def returned(body: Body) -> str:
    return "void" if body.ret == NONE else declared_type(body.locals[0])


def method_name(func: Func) -> str:
    return func.name.rpartition(".")[2]


def thunk_name(cls: str, func: Func) -> str:
    return "tt_t" + c_function(f"{cls}.{method_name(func)}").removeprefix("tt_m")


def vtable_types(prog: Program, bodies: dict[str, Body]) -> tuple[list[str], list[str]]:
    names = open_order(prog)
    typedefs = ["typedef struct tt_vt tt_vt;"]
    typedefs += [f"typedef struct tt_vt_{n} tt_vt_{n}; typedef struct tt_V_{n} tt_V_{n};" for n in map(c_name, names)]
    structs = [HEAD] if names else []
    for name in names:
        n, base = c_name(name), prog.classes[name].base
        first = "tt_vt head;" if base is None else f"tt_vt_{c_name(base)} base;"
        offsets = " ".join(f"int64_t o_{f};" for f in prog.classes[name].fields)
        methods = " ".join(
            f"{returned(bodies[f.name])} (*m_{method_name(f)})({', '.join(['void *', *parameters(bodies[f.name])])});"
            for f in slots(prog, name)
        )
        structs.append(f"struct tt_vt_{n} {{ {first} {offsets} {methods} }};")
        structs.append(f"struct tt_V_{n} {{ const tt_vt_{n} *vt; void *data; }};")
    return typedefs, structs


def head(prog: Program, cls: str) -> str:
    c = c_name(cls)
    eq = f"tt_ve_{c}" if prog.classes[cls].by_fields or cls in user_equality(prog) else "NULL"
    ident = prog.class_ranges()[cls][0]
    name = prog.shown_as.get(cls, cls.partition("[")[0]).encode()
    text = "".join(f"\\{b:03o}" for b in name)
    return f'{{{ident}, sizeof(tt_C_{c}), tt_vd_{c}, tt_vc_{c}, tt_vr_{c}, tt_vs_{c}, {eq}, "{text}", {len(name)}}}'


def fits(prog: Program, cls: str, slot: Func) -> bool:
    own = prog.funcs.get(f"{cls}.{method_name(slot)}")
    return own is not None and own.signature == slot.signature


def initializer(prog: Program, cls: str, level: str) -> str:
    base = prog.classes[level].base
    first = head(prog, cls) if base is None else initializer(prog, cls, base)
    fields = prog.classes[cls].fields
    offsets = [f"offsetof(tt_C_{c_name(cls)}, f_{f})" if f in fields else "0" for f in prog.classes[level].fields]
    methods = [thunk_name(cls, f) if fits(prog, cls, f) else "NULL" for f in slots(prog, level)]
    return f"{{{', '.join([first, *offsets, *methods])}}}"


def level(prog: Program, cls: str) -> str:
    base = prog.classes[cls].base
    return cls if cls in prog.open_classes() or base is None else base


def boxed_classes(prog: Program) -> list[str]:
    return sorted({cls for cls, _ in prog.boxings})


def boxed_as(prog: Program, target: str) -> list[str]:
    return [cls for cls in boxed_classes(prog) if target in ancestry(prog.classes, cls)]


def thunk(cls: str, func: Func, body: Body, callee: str) -> str:
    params = parameters(body)
    names = [f"a{i}" for i in range(len(params))]
    declared = ", ".join(["void *self", *(f"{t} {n}" for t, n in zip(params, names, strict=True))])
    call = f"{callee}({', '.join([f'(tt_C_{c_name(cls)} *)self', *names])})"
    ret = returned(body)
    return f"static {ret} {thunk_name(cls, func)}({declared}) {{ {'' if ret == 'void' else 'return '}{call}; }}"


def class_thunks(cls: str) -> list[str]:
    c = c_name(cls)
    return [
        f"static void tt_vd_{c}(void *p) {{ tt_drop_C_{c}(p); }}",
        f"static void tt_vc_{c}(void *d, void *s) {{ *(tt_C_{c} *)d = tt_copy_C_{c}(s); }}",
        f"static void tt_vr_{c}(void *p) {{ tt_repr_C_{c}(p); }}",
        f"static void tt_vs_{c}(void *p) {{ tt_print_C_{c}(p); }}",
        f"static bool tt_ve_{c}(void *a, void *b) {{ return tt_eq_C_{c}(a, b); }}",
    ]


def box_equal(prog: Program, name: str) -> str:
    v = f"tt_V_{c_name(name)}"
    head = f"static bool tt_eq_{v[3:]}({v} *a, {v} *b)"
    if method_of(prog.funcs, name, "__eq__") is not None:
        slot = f"((const tt_vt_{c_name(name)} *)a->vt)->m___eq__"
        return f"{head} {{ if (tt_unwinding) return false; return {slot}(a->data, b); }}"
    return (
        f"{head} {{ const tt_vt *x = (const tt_vt *)a->vt, *y = (const tt_vt *)b->vt; "
        "return x->cls == y->cls && x->eq(a->data, b->data); }"
    )


def box_thrown(prog: Program, name: str) -> list[str]:
    if not prog.classes[name].thrown:
        return []
    v, numbers = f"tt_V_{c_name(name)}", prog.class_ranges()
    cases = " ".join(
        f"case {numbers[cls][0]}: {{ tt_C_{c} x = *(tt_C_{c} *)v.data; tt_free(v.data); "
        f"tt_throw_C_{c}(x, line); break; }}"
        for cls in boxed_as(prog, name)
        for c in [c_name(cls)]
    )
    return [f"static void tt_throw_{v[3:]}({v} v, int line) {{ switch (((const tt_vt *)v.vt)->cls) {{ {cases} }} }}"]


def box_functions(prog: Program, name: str) -> list[str]:
    v, h = f"tt_V_{c_name(name)}", "const tt_vt *h = (const tt_vt *)p->vt;"
    return [
        f"static void tt_drop_{v[3:]}({v} *p) {{ {h} if (h) h->drop(p->data); tt_free(p->data); }}",
        f"static {v} tt_copy_{v[3:]}({v} *p) {{ {h} {v} r = {{p->vt, tt_alloc(h->size)}}; h->copy(r.data, p->data); "
        "return r; }",
        f"static void tt_repr_{v[3:]}({v} *p) {{ {h} h->repr(p->data); }}",
        f"static void tt_print_{v[3:]}({v} *p) {{ {h} h->str(p->data); }}",
        box_equal(prog, name),
        *([same_or_equal(DynT(name))] if name in user_equality(prog) else []),
        *box_thrown(prog, name),
        *shown_functions(DynT(name)),
    ]


def table_function(prog: Program, cls: str, target: str) -> str:
    at, t = target if prog.classes[target].protocol else level(prog, cls), c_name(target)
    held = f"static const tt_vt_{c_name(at)} v = {initializer(prog, cls, at)};"
    return f"static const tt_vt_{t} *{table_name(cls, target)}(void) {{ {held} return (const tt_vt_{t} *)&v; }}"


def cast_function(prog: Program, target: str) -> str:
    t, numbers = c_name(target), prog.class_ranges()
    held = boxed_as(prog, target)
    start = f"static const tt_vt_{t} *tt_dyn_as_{t}(const tt_vt *vt)"
    if not prog.classes[target].protocol and not any(prog.classes[cls].protocols for cls in held):
        return f"{start} {{ return (const tt_vt_{t} *)vt; }}"
    cases = " ".join(f"case {numbers[cls][0]}: return {table_name(cls, target)}();" for cls in held)
    return f"{start} {{ switch (vt->cls) {{ {cases} default: return NULL; }} }}"


def class_tables(prog: Program, cls: str, bodies: dict[str, Body]) -> list[str]:
    opened = set(prog.open_classes())
    targets = [name for name in ancestry(prog.classes, cls) if name in opened]
    defs = [*class_thunks(cls), *(table_function(prog, cls, target) for target in targets)]
    for f in [f for name in targets for f in slots(prog, name) if fits(prog, cls, f)]:
        own = prog.funcs[f"{cls}.{method_name(f)}"]
        defs.append(thunk(cls, own, bodies[own.name], c_function(own.name)))
    return defs


def vtable_functions(prog: Program, bodies: dict[str, Body]) -> list[str]:
    opened = open_order(prog)
    defs = [d for n in opened for d in [*box_functions(prog, n), cast_function(prog, n)]]
    if defs:
        defs.append(
            "static bool tt_isa(const tt_vt *vt, int64_t low, int64_t high) { "
            "return vt->cls >= low && vt->cls < high; }"
        )
        defs.append("static tt_str tt_class_name(const tt_vt *vt) { return tt_str_new(vt->name, vt->name_len); }")
    for cls, target in sorted(prog.boxings):
        c, t = c_name(cls), c_name(target)
        defs.append(
            f"static tt_V_{t} tt_box_{c}_as_{t}(tt_C_{c} v) {{ tt_V_{t} b = "
            f"{{{table_name(cls, target)}(), tt_alloc(sizeof v)}}; *(tt_C_{c} *)b.data = v; return b; }}"
        )
    defs += [d for cls in boxed_classes(prog) for d in class_tables(prog, cls, bodies)]
    return list(dict.fromkeys(defs))
