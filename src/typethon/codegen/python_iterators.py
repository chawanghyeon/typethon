from dataclasses import dataclass

from typethon.codegen.c_names import c_function, ctype, mangle
from typethon.codegen.generators import DONE, resume_function
from typethon.codegen.python_values import dropped, local_type, to_python, value_of
from typethon.codegen.python_visits import Visits, reach_function, see_object
from typethon.codegen.values import drop
from typethon.middle.program import Func, Param
from typethon.middle.types import NONE, ClassT, FnT, IterT, Mode, Type, is_copy

FLAGS = "Py_TPFLAGS_DEFAULT | Py_TPFLAGS_DISALLOW_INSTANTIATION"
COLLECTED = "Py_TPFLAGS_HAVE_GC"


def resting(given: str) -> str:
    return given.replace("tt_py_give", "tt_py_rest", 1)


def lapsing(given: str) -> str:
    return given.replace("tt_py_give", "tt_py_lapse_uses", 1)


def within(steps: list[str], whole: bool) -> list[str]:
    if not whole:
        return steps
    return [step.replace("w->running = ", "w->running = tt_in_library = ") for step in steps]


def handed(t: Type, place: str) -> str:
    unused = "" if is_copy(t) else drop(t, place)
    return f"made = {to_python(t, place)}; {unused}"


def resumed(made: IterT, m: str, unread: str) -> str:
    last = (
        "" if made.result == NONE else f"else if (done) {{ {handed(made.result, '&w->g._0')} w->g.state = {DONE}; }} "
    )
    return (
        f"static PyObject *tt_py_resumed_{m}(tt_py_walk_{m} *w, int how) {{ w->running = true; PyObject *made = NULL; "
        f"{ctype(made.item)} item = {resume_function(made)}(&w->g, how); bool done = tt_unwinding || w->g.state < 0; "
        "if (tt_unwinding) tt_py_raise(); "
        f"{last}else if (!done) {{ {handed(made.item, '&item')} }} w->running = false; "
        f"if (!done) return made; {unread}tt_py_held held = tt_py_hold(); "
        f"tt_py_walked_{m}(w); tt_py_unhold(held); return tt_py_returned(made); }}"
    )


def stepped(m: str, begins: bool) -> str:
    begun = f" && tt_py_begun_{m}(w)" if begins else ""
    return f"return tt_py_resting(w->running) && w->owner{begun} ? tt_py_resumed_{m}(w, 0) : NULL;"


def shut(made: IterT) -> str:
    return (
        f"if (w->g.state > 0) {{ tt_close_begin(); {resume_function(made)}(&w->g, true); "
        f"tt_generator_exit_end(TT_EXIT_IGNORED); }} tt_drop_{mangle(made)}(&w->g); "
        "if (tt_unwinding) tt_py_raise(); "
    )


def unstarted(made: IterT) -> str:
    return f"if (w->g.state == 0) {{ w->running = true; tt_drop_{mangle(made)}(&w->g); }} "


def sent(m: str) -> str:
    return (
        f"static PyObject *tt_py_send_{m}(PyObject *self, PyObject *given) {{ {walked_object(m)} "
        "if (w->owner && !w->running && w->g.state == 0 && !tt_py_begins(given)) return NULL; "
        f"return tt_py_ended(tt_py_step_{m}(self)); }}"
    )


def thrown(made: IterT, m: str) -> str:
    return (
        f"static PyObject *tt_py_throw_{m}(PyObject *self, PyObject *const *given, Py_ssize_t n) {{ "
        f"{walked_object(m)} PyObject *value = tt_py_error_given(given, n); if (!value) return NULL; "
        "if (!tt_py_resting(w->running)) { Py_DECREF(value); return NULL; } "
        "if (!w->owner) { tt_py_again(value); Py_DECREF(value); return NULL; } "
        f"bool begun = w->g.state != 0; {unstarted(made)}"
        f"tt_py_throw_in(value, begun); return tt_py_ended(tt_py_resumed_{m}(w, 2)); }}"
    )


def closing(made: IterT, m: str) -> list[str]:
    return [
        sent(m),
        thrown(made, m),
        f"static PyObject *tt_py_close_{m}(PyObject *self, PyObject *unused) {{ (void)unused; {walked_object(m)} "
        "if (!tt_py_resting(w->running)) return NULL; if (!w->owner) return Py_NewRef(Py_None); "
        f"{unstarted(made)}tt_close_begin(); return tt_py_shut(tt_py_resumed_{m}(w, 2)); }}",
        f"static PyMethodDef tt_py_walk_methods_{m}[] = "
        f'{{{{"close", tt_py_close_{m}, METH_NOARGS, NULL}}, {{"send", tt_py_send_{m}, METH_O, NULL}}, '
        f'{{"throw", (PyCFunction)(void (*)(void))tt_py_throw_{m}, METH_FASTCALL, NULL}}, {{NULL, NULL, 0, NULL}}}};',
    ]


def left(made: IterT) -> str:
    return (
        f"if (w->owner) {{ w->running = true; {shut(made)}w->running = false; "
        "if (PyErr_Occurred()) PyErr_WriteUnraisable((PyObject *)Py_TYPE(self)); } "
    )


def deallocator(name: str, dropped: str, collected: bool) -> str:
    body = f"{dropped} tt_py_free(self);"
    freed = f"Py_TRASHCAN_BEGIN(self, {name}) {body} Py_TRASHCAN_END" if collected else body
    return f"static void {name}(PyObject *self) {{ tt_py_unseen(self); {freed} }}"


def walked_object(m: str) -> str:
    return f"tt_py_walk_{m} *w = (tt_py_walk_{m} *)self;"


def walker_steps(m: str, step: str, leave: str, seen: str, methods: str = "") -> list[str]:
    own = walked_object(m)
    collected = f"{{Py_tp_traverse, (void *)tt_py_traverse_walk_{m}}}, {{Py_tp_finalize, (void *)tt_py_finish_{m}}}, "
    return [
        *(reach_function(f"walk_{m}", f"{own} if (!w->owner) return 0; {seen}") if seen else []),
        f"static PyObject *tt_py_step_{m}(PyObject *self) {{ {own} {step} }}",
        f"static void tt_py_finish_{m}(PyObject *self) {{ {own} tt_py_aside kept = tt_py_put_aside(); "
        f"{leave}tt_py_walked_{m}(w); tt_py_take_back(kept); }}",
        deallocator(f"tt_py_leave_{m}", f"tt_py_finish_{m}(self);", bool(seen)),
        f"static PyType_Slot tt_py_walk_slots_{m}[] = {{{{Py_tp_iter, (void *)PyObject_SelfIter}}, {methods}"
        f"{collected if seen else ''}"
        f"{{Py_tp_iternext, (void *)tt_py_step_{m}}}, {{Py_tp_dealloc, (void *)tt_py_leave_{m}}}, {{0, NULL}}}};",
        f'static PyType_Spec tt_py_walk_spec_{m} = {{"generator", sizeof(tt_py_walk_{m}), 0, '
        f"{FLAGS}{f' | {COLLECTED}' if seen else ''}, "
        f"tt_py_walk_slots_{m}}};",
    ]


def generator_steps(made: IterT, m: str, seen: str, unread: str = "", begins: bool = False) -> list[str]:
    methods = f"{{Py_tp_methods, (void *)tt_py_walk_methods_{m}}}, "
    seen = f"if (w->running) return 0; {seen}" if seen else ""
    steps = walker_steps(m, stepped(m, begins), left(made), seen, methods)
    at = len(steps) - 4
    return [resumed(made, m, unread), *steps[:at], *closing(made, m), *steps[at:]]


@dataclass(frozen=True)
class Kept:
    param: Param
    number: int
    held: bool
    ref: bool
    watched: bool

    @property
    def local(self) -> str:
        return f"b{self.number}" if self.held else f"_{self.number + 1}"

    @property
    def place(self) -> str:
        return f"w->{self.local}" if self.held or self.ref else self.local

    def declared(self) -> str:
        watch = f" PyObject *w{self.number};" if self.watched else ""
        return f"{'tt_py_object *' if self.held else local_type(self.param.type) + ' '}{self.local};{watch}"

    def stored(self) -> str:
        value = f"(tt_py_object *)Py_NewRef((PyObject *){self.local})" if self.held else self.local
        shared = f" Py_INCREF({self.place}.origin);" if isinstance(self.param.type, FnT) else ""
        watch = f" w->w{self.number} = w{self.number};" if self.watched else ""
        return f"{self.place} = {value};{shared}{watch}"

    def released(self, taken: str = "") -> str:
        if self.held:
            return f"{taken}tt_py_lapse({self.place}); Py_CLEAR({self.place});"
        if isinstance(self.param.type, FnT):
            return f"Py_CLEAR({self.place}.origin);"
        watch = f" tt_py_loosen(w->w{self.number}, tt_py_lapse); Py_CLEAR(w->w{self.number});" if self.watched else ""
        return dropped([(self.param.type, f"&{self.place}")]) + watch

    def seen(self, visits: Visits) -> str:
        if self.held:
            return see_object(f"(PyObject *){self.place}") if visits.holds(self.param.type) else ""
        if isinstance(self.param.type, FnT):
            return see_object(f"{self.place}.origin")
        watch = see_object(f"w->w{self.number}") if self.watched else ""
        return f"{visits.see(self.param.type, f'&{self.place}')} {watch}".strip()

    def unread(self, label: str) -> str:
        at = f'&(const tt_py_at){{.fn = "{label}", .name = "{self.param.name}"}}'
        return f"if (!PyErr_Occurred() && !tt_py_unread({at}, w->w{self.number})) Py_CLEAR(made); "

    def passed(self) -> str:
        t = self.param.type
        if self.held:
            assert isinstance(t, ClassT)
            return f"&{value_of(t, self.place)}"
        return f"&{self.place}{'.head' if isinstance(t, FnT) else ''}" if self.ref else self.place


@dataclass(frozen=True)
class Walker:
    func: Func
    given: list[Kept]
    whole: bool
    uses: tuple[str, str]

    @property
    def name(self) -> str:
        return c_function(self.func.name)

    @property
    def lent(self) -> list[Kept]:
        return [k for k in self.given if k.held]

    @property
    def begins(self) -> bool:
        return bool(self.lent or self.uses[0])

    def beginning(self) -> str:
        taken, returned = self.uses
        claims = [f"tt_py_borrow({k.place}, {str(k.param.mode == Mode.INOUT).lower()})" for k in self.lent]
        lines = [f"static bool tt_py_begun_{self.name}(tt_py_walk_{self.name} *w) {{", "if (w->taken) return true;"]
        lines.append("w->running = true;")
        for at, claim in enumerate([*claims, *([taken] if taken else [])]):
            undone = " ".join(f"tt_py_release({k.place});" for k in self.lent[:at])
            lines.append(f"if (!{claim}) {{ {undone} w->running = false; return false; }}")
        lines += [*(f"tt_py_rested({k.place});" for k in self.lent), resting(returned)]
        return " ".join([*lines, "w->running = false; return w->taken = true; }"])

    def waiting(self) -> str:
        lapsed = [f"tt_py_lapse({k.place});" for k in self.lent]
        return " ".join([*lapsed, lapsing(self.uses[1]), "w->taken = false;"])

    def declared(self, visits: Visits) -> str:
        made, m = self.func.ret, self.name
        assert isinstance(made, IterT)
        kept = [k for k in self.given if k.held or k.ref]
        taken = "if (w->taken) "
        fields, freed = (" ".join(x) for x in ([k.declared() for k in kept], [k.released(taken) for k in kept]))
        given = f"{taken}{lapsing(self.uses[1])}" if self.uses[1] else ""
        walk, seen = f"tt_py_walk_{m}", " ".join([*(k.seen(visits) for k in kept), visits.see(made, "&w->g")]).strip()
        unread = "".join(k.unread(self.func.qualified) for k in kept if k.watched)
        lines = [
            f"typedef struct {{ tt_py_object head; bool owner, running, taken; {fields} {ctype(made)} g; }} {walk};",
            f"static PyTypeObject *tt_py_walker_{m};",
            f"static void tt_py_walked_{m}({walk} *w) {{ if (!w->owner) return; w->owner = false; {given} {freed} }}",
            *([self.beginning()] if self.begins else []),
            *within(generator_steps(made, m, seen, unread, self.begins), self.whole),
        ]
        return "\n".join(lines) + "\n"

    def begun(self, undo: list[str]) -> list[str]:
        m, returned = self.name, self.uses[1]
        return [
            f"tt_py_walk_{m} *w = (tt_py_walk_{m} *)tt_py_alloc(tt_py_walker_{m}, sizeof *w);",
            f"if (!w) {{ {returned} {' '.join(undo)} return NULL; }}",
            "w->owner = w->taken = true; w->running = false;",
            *(k.stored() for k in self.given if k.held or k.ref),
            f"w->g = {m}({', '.join(k.passed() for k in self.given)});",
            *(f"tt_py_rested({k.place});" for k in self.lent),
            *(f"tt_py_loosen(w->w{k.number}, tt_py_rested);" for k in self.given if k.watched),
            resting(returned),
            f"if (tt_unwinding) {{ tt_py_walked_{m}(w); Py_DECREF(w); return tt_py_raise(); }}",
            f"{self.waiting()} return tt_py_made(&w->head);",
        ]


def walker_added(m: str) -> tuple[str, str]:
    return f"tt_py_walker_{m}", f"tt_py_walk_spec_{m}"
