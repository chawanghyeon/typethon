from collections.abc import Callable, Iterator

from typethon.codegen.c_definitions import prototype
from typethon.codegen.c_names import c_name, ctype, mangle
from typethon.codegen.callables import block_name, boxed_closures, captured_types, free_name
from typethon.codegen.generators import locals_of, suspensions
from typethon.codegen.values import live_entry, variants
from typethon.codegen.vtables import boxed_as
from typethon.middle.program import Program
from typethon.middle.special import reached_types
from typethon.middle.types import EXCEPTION, BoxFnT, ClassT, DictT, DynT, IterT, ListT, OptT, TupleT, Type, UnionT
from typethon.mir.body import Body, Kind
from typethon.mir.dataflow import solve
from typethon.mir.drops import MaybeInit, tracked_paths

SEER = "tt_py_seer *s"


def seen(given: str) -> str:
    return f"if ({given}) return 1;"


def see_object(at: str) -> str:
    return seen(f"tt_py_see_object({at}, s)")


class Visits:
    def __init__(self, prog: Program, bodies: list[Body]) -> None:
        self.prog = prog
        self.bodies = {body.name: body for body in bodies}
        self.closures = boxed_closures(bodies)
        self.known: dict[Type, bool] = {}
        self.made: dict[Type, str] = {}

    def holds(self, t: Type) -> bool:
        if t not in self.known:
            self.known[t] = any(isinstance(part, BoxFnT) or part == EXCEPTION for part in self.reached(t))
        return self.known[t]

    def reached(self, t: Type) -> Iterator[Type]:
        work, seen = [t], {t}
        while work:
            for part in reached_types(self.prog.classes, work.pop()):
                yield part
                if type(part) is IterT and part.func in self.bodies:
                    kept = {d.ty for d in self.bodies[part.func].locals if d.owns_heap} - seen
                    seen |= kept
                    work += kept

    def see(self, t: Type, at: str) -> str:
        if not self.holds(t):
            return ""
        if t == EXCEPTION:
            return seen(f"tt_py_see_exception({at}, s)")
        name = f"tt_see_{mangle(t)}"
        if t not in self.made:
            self.made[t] = ""
            head = f"static int {name}(void *at, {SEER}) {{ {ctype(t)} *p = at;"
            deeper = f"if (!tt_py_deeper(s, {name}, p)) return 0;"
            self.made[t] = f"{head} {deeper} {self.parts(t)} s->depth--; return 0; }}"
        return seen(f"{name}({at}, s)")

    def parts(self, t: Type) -> str:
        by_kind: list[tuple[type[Type], Callable[..., str]]] = [
            (ListT, self.listed),
            (DictT, self.entries),
            (OptT, self.optional),
            (TupleT, self.items),
            (UnionT, self.members),
            (DynT, self.boxed),
            (ClassT, self.fields),
            (BoxFnT, self.called),
            (IterT, self.frame),
        ]
        return next((parts(t) for kind, parts in by_kind if isinstance(t, kind)), "(void)p;")

    def listed(self, t: ListT) -> str:
        return f"for (int64_t i = 0; i < p->len; i++) {{ {self.see(t.elem, '&p->data[i]')} }}"

    def entries(self, t: DictT) -> str:
        held = f"{self.see(t.key, '&p->keys.data[i]')} {self.see(t.value, '&p->vals.data[i]')}"
        return f"for (int64_t i = 0; i < p->keys.len; i++) if ({live_entry('&p->gone', 'i')}) {{ {held} }}"

    def optional(self, t: OptT) -> str:
        return f"if (p->has) {{ {self.see(t.inner, f'tt_val_{mangle(t)}(p)')} }}"

    def items(self, t: TupleT) -> str:
        return " ".join(self.see(e, f"&p->f{i}") for i, e in enumerate(t.elems))

    def members(self, t: UnionT) -> str:
        return variants(t, lambda member, name: self.see(member, f"&p->{name}"), "p->tag")

    def boxed(self, t: DynT) -> str:
        numbers = self.prog.class_ranges()
        cases = [
            f"case {numbers[name][0]}: {self.see(ClassT(name), f'(tt_C_{c_name(name)} *)p->data')} break;"
            for name in boxed_as(self.prog, t.name)
            if self.holds(ClassT(name))
        ]
        return f"if (p->vt) switch (((const tt_vt *)p->vt)->cls) {{ {' '.join(cases)} default: break; }}"

    def fields(self, t: ClassT) -> str:
        return " ".join(self.see(ft, f"&p->f_{name}") for name, ft in self.prog.classes[t.name].fields.items())

    def called(self, t: BoxFnT) -> str:
        captured = " ".join(
            f"if ((*p)->release == {free_name(c)}) {{ {block_name(c)} *b = ({block_name(c)} *)*p; {held} }}"
            for c in self.closures
            if c.sig == t.sig
            for held in [" ".join(self.see(e, f"&b->c{i}") for i, e in enumerate(captured_types(self.prog, c)))]
            if held.strip()
        )
        return f"if (*p && (*p)->refs == 1) {{ {seen('s->at(s, &(*p)->origin, true)')} {captured} }}"

    def standing(self, t: IterT) -> Iterator[list[int]]:
        body = self.bodies[t.func]
        analysis = MaybeInit(body, tracked_paths(body, self.prog.fields()))
        states = solve(body, analysis)
        owned = [i for i, d in enumerate(body.locals) if i and d.owns_heap and d.kind is not Kind.ABSENT]
        yield [i for i in owned if i <= body.arg_count]
        for point in suspensions(body):
            state = states[point.target]
            yield [i for i in owned if state is not None and not state[1] & analysis.local_mask(i)]

    def frame(self, t: IterT) -> str:
        held, types = locals_of(self.prog.funcs[t.func].recursive).replace("g->", "p->"), self.bodies[t.func].locals
        cases = [
            f"case {k}: {' '.join(self.see(types[i].ty, f'&{held}{i}') for i in kept)} break;"
            for k, kept in enumerate(self.standing(t))
        ]
        return f"switch (p->state) {{ {' '.join(cases)} default: break; }}"

    def definitions(self) -> list[str]:
        made = [text for text in self.made.values() if text]
        return [*map(prototype, made), *made]


def reach_function(m: str, body: str) -> list[str]:
    return [
        f"static int tt_py_reach_{m}(PyObject *self, {SEER}) {{ {body} return 0; }}",
        f"static int tt_py_traverse_{m}(PyObject *self, visitproc visit, void *arg) {{ "
        f"return tt_py_traversed(self, visit, arg, tt_py_reach_{m}); }}",
    ]
