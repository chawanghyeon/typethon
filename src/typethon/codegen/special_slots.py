from dataclasses import dataclass

from typethon.codegen.c_names import c_function, ctype, mangle
from typethon.codegen.exports import shown_fields, special_methods, walked_items
from typethon.codegen.module_uses import ModuleUses
from typethon.codegen.python_calls import (
    Entry,
    bound_by_dict,
    called_by_name,
    method_row,
    python_name,
    text_signature,
    wrapper,
)
from typethon.codegen.python_iterators import generator_steps, lapsing, resting, walker_steps, within
from typethon.codegen.python_values import running, to_python, value_of
from typethon.codegen.python_visits import see_object
from typethon.middle.program import Func, Program, completion
from typethon.middle.special import BACKWARD, BINARY, EXTENDS, REFLECTED, RETURNS_SELF, reached_classes, reached_types
from typethon.middle.types import BOOL, BoxFnT, ClassT, IterT, Mode, Type
from typethon.mir.body import Body

UNARY_SLOTS = {
    "__repr__": "tp_repr",
    "__str__": "tp_str",
    "__neg__": "nb_negative",
    "__pos__": "nb_positive",
    "__invert__": "nb_invert",
    "__abs__": "nb_absolute",
    "__int__": "nb_int",
    "__float__": "nb_float",
}
BINARY_SLOTS = {
    "__add__": "nb_add",
    "__sub__": "nb_subtract",
    "__mul__": "nb_multiply",
    "__and__": "nb_and",
    "__or__": "nb_or",
    "__xor__": "nb_xor",
    "__truediv__": "nb_true_divide",
    "__floordiv__": "nb_floor_divide",
    "__mod__": "nb_remainder",
    "__matmul__": "nb_matrix_multiply",
    "__divmod__": "nb_divmod",
}
LOOKED_UP = {
    "__enter__",
    "__exit__",
    "__reduce__",
    "__format__",
    "__bytes__",
    "__round__",
    "__floor__",
    "__ceil__",
    "__trunc__",
    BACKWARD,
    "__replace__",
}
ORDERS = {"__ne__": "Py_NE", "__lt__": "Py_LT", "__le__": "Py_LE", "__gt__": "Py_GT", "__ge__": "Py_GE"}
COMPARED_BASES = ("Mapping", "Set")
MIRRORED = {"__gt__": "__lt__", "__ge__": "__le__"}
UPDATING_SLOTS = {
    "__iadd__": "nb_inplace_add",
    "__isub__": "nb_inplace_subtract",
    "__imul__": "nb_inplace_multiply",
    "__iand__": "nb_inplace_and",
    "__ior__": "nb_inplace_or",
    "__ixor__": "nb_inplace_xor",
    "__itruediv__": "nb_inplace_true_divide",
    "__ifloordiv__": "nb_inplace_floor_divide",
    "__imod__": "nb_inplace_remainder",
    "__imatmul__": "nb_inplace_matrix_multiply",
    "__ilshift__": "nb_inplace_lshift",
    "__irshift__": "nb_inplace_rshift",
    "__ipow__": "nb_inplace_power",
}


OPERATORS = {*BINARY.values(), *REFLECTED.values(), *UPDATING_SLOTS, *ORDERS, "__eq__"}
UNKNOWN = "Py_NewRef(Py_NotImplemented)"
EXIT_TAKES = ["$self", "/", "exc_type", "exc_value", "traceback"]


def special_entry(func: Func) -> Entry:
    name, plain = func.name.rpartition(".")[2], called_by_name(func)
    if name in OPERATORS:
        return Entry(plain.head, plain.bind, fail="return tt_py_unfit();")
    if name == "__exit__":
        reads = str(func.params[1].type != BOOL).lower()
        leaving = f'tt_py_leaving("{func.qualified}", args, nargs, kw, given, {reads})'
        return Entry(plain.head, f"if (!{leaving}) return NULL;")
    return plain


def called_by_dict(func: Func) -> Entry:
    head = f"static PyObject *{python_name(func)}(PyObject *self, PyObject *args, PyObject *kw) {{"
    return Entry(head, bound_by_dict(1))


def special_row(func: Func) -> str:
    name = func.name.rpartition(".")[2]
    return method_row(func, text_signature(name, EXIT_TAKES, []) if name == "__exit__" else None)


@dataclass
class Slots:
    prog: Program
    type: ClassT
    uses: ModuleUses
    bodies: dict[str, Body]

    def __post_init__(self) -> None:
        self.name = mangle(self.type)
        self.funcs = special_methods(self.prog, self.type)
        self.functions: dict[str, str] = {}
        self.table: dict[str, str] = {}
        self.wrappers = [
            wrapper(f, self.bodies[f.name], self.uses, called_by_dict(f) if name == "__call__" else special_entry(f))
            for name, f in self.funcs.items()
            if name != "__iter__"
        ]
        self.shown()
        self.unary()
        self.binary()
        self.updating()
        self.sized()
        self.items()
        self.compared()
        self.hashed()
        if "__call__" in self.funcs:
            self.table["tp_call"] = python_name(self.funcs["__call__"])
        self.stepped()
        if iterates(self.prog, self.type):
            self.table["tp_iter"] = f"tt_py_iter_{self.name}"

    def wrapped(self, name: str) -> str:
        return python_name(self.funcs[name]) if name in self.funcs else "NULL"

    def asked(self, name: str, args: str = "NULL", count: int = 0) -> str:
        return f"{self.wrapped(name)}(self, {args}, {count}, NULL)"

    def mirrored(self, name: str) -> str:
        return f"Py_TYPE(other) == Py_TYPE(self) ? {self.wrapped(name)}(other, &self, 1, NULL) : {UNKNOWN}"

    def slot(self, slots: str | list[str], result: str, params: str, body: str) -> None:
        names = [slots] if isinstance(slots, str) else slots
        function = f"tt_py_{names[0]}_{self.name}"
        self.functions[function] = f"static {result}{function}({params}) {{ {body} }}"
        self.table |= dict.fromkeys(names, function)

    def generated(self, name: str) -> tuple[str, str]:
        shows = ("__repr__", "__str__") if name == "__repr__" else (name,)
        classes = reached_classes(self.prog.classes, self.type)
        return self.uses.around(f"{cls}.{method}" for cls in classes for method in shows)

    def shown(self) -> None:
        if not self.prog.classes[self.type.name].by_fields or "__repr__" in self.funcs:
            return
        if self.holds_function():
            self.shown_by_python()
            return
        show = f"tt_py_show_{self.name}"
        self.functions[show] = (
            f"static void {show}(PyObject *self) {{ tt_repr_{self.name}(&{value_of(self.type, 'self')}); }}"
        )
        taken, given = self.generated("__repr__")
        text = f"tt_py_render(self, {show})"
        guarded = f"if (!{taken}) return NULL; PyObject *text = {text}; {given} return text;"
        self.slot("tp_repr", "PyObject *", "PyObject *self", guarded if taken else f"return {text};")

    def holds_function(self) -> bool:
        return any(isinstance(t, BoxFnT) for t in reached_types(self.prog.classes, self.type))

    def fields_without(self, left: set[str]) -> dict[str, Type]:
        fields = shown_fields(self.prog.classes[self.type.name])
        return {name: t for name, t in fields.items() if name not in left}

    def shown_by_python(self) -> None:
        left = self.prog.classes[self.type.name].unshown
        names = ", ".join(f'"{name}"' for name in self.fields_without(left))
        body = (
            f"static const char *const names[] = {{{names}}}; "
            f'return tt_py_shown(self, "{self.type.name}", names, {self.shown_items()});'
        )
        self.slot("tp_repr", "PyObject *", "PyObject *self", body)

    def shown_items(self) -> str:
        return self.field_items("items", self.fields_without(self.prog.classes[self.type.name].unshown))

    def field_items(self, label: str, fields: dict[str, Type]) -> str:
        name, value = f"tt_py_{label}_{self.name}", value_of(self.type, "self")
        items = " ".join(
            f"if (ok) {{ PyObject *v = {running(ft, to_python(ft, f'&{value}.f_{field}'))}; ok = v != NULL; "
            f"if (ok) PyTuple_SET_ITEM(items, {k}, v); }}"
            for k, (field, ft) in enumerate(fields.items())
        )
        source = (
            f"static PyObject *{name}(PyObject *self) {{ tt_py_object *b = (tt_py_object *)self; "
            f"PyObject *items = PyTuple_New({len(fields)}); bool ok = items && tt_py_borrow(b, false), taken = ok; "
            f"{items} if (taken) tt_py_release(b); if (!ok) Py_CLEAR(items); return items; }}"
        )
        self.functions[name] = source
        return name

    def unary(self) -> None:
        for name, slot in UNARY_SLOTS.items():
            if name in self.funcs:
                self.slot(slot, "PyObject *", "PyObject *self", f"return {self.asked(name)};")

    def binary(self) -> None:
        for name, slot in BINARY_SLOTS.items():
            back = name.replace("__", "__r", 1)
            if name in self.funcs or back in self.funcs:
                given = f"tt_py_type_{self.name}, {self.wrapped(name)}, {self.wrapped(back)}"
                self.slot(slot, "PyObject *", "PyObject *a, PyObject *b", f"return tt_py_binary(a, b, {given});")
        if "__pow__" in self.funcs or "__rpow__" in self.funcs:
            given = f"tt_py_type_{self.name}, {self.wrapped('__pow__')}, {self.wrapped('__rpow__')}"
            body = f"PyObject *const given[] = {{a, b, c}}; return tt_py_power(given, {given});"
            self.slot("nb_power", "PyObject *", "PyObject *a, PyObject *b, PyObject *c", body)

    def updating(self) -> None:
        for name, slot in UPDATING_SLOTS.items():
            if name not in self.funcs:
                continue
            power = name == "__ipow__"
            params = "PyObject *self, PyObject *other" + (", PyObject *mod" if power else "")
            unused = "(void)mod; " if power else ""
            self.slot(slot, "PyObject *", params, f"{unused}return {self.asked(name, '&other', 1)};")

    def sized(self) -> None:
        if "__len__" in self.funcs:
            body = f"return tt_py_length({self.asked('__len__')});"
            self.slot(["mp_length", "sq_length"], "Py_ssize_t ", "PyObject *self", body)
        if "__bool__" in self.funcs:
            self.slot("nb_bool", "int ", "PyObject *self", f"return tt_py_truth({self.asked('__bool__')});")
        if "__contains__" in self.funcs:
            body = f"return tt_py_truth({self.asked('__contains__', '&item', 1)});"
            self.slot("sq_contains", "int ", "PyObject *self, PyObject *item", body)

    def items(self) -> None:
        if "__getitem__" in self.funcs:
            body = f"return {self.asked('__getitem__', '&key', 1)};"
            self.slot("mp_subscript", "PyObject *", "PyObject *self, PyObject *key", body)
            self.table["sq_item"] = "tt_py_item"
        if "__setitem__" not in self.funcs and "__delitem__" not in self.funcs:
            return
        done = {
            name: self.asked(name, "given", count) if name in self.funcs else f'tt_py_lacking("{name}")'
            for name, count in (("__setitem__", 2), ("__delitem__", 1))
        }
        body = (
            "PyObject *const given[] = {key, value}; (void)given; "
            f"return tt_py_stored(value ? {done['__setitem__']} : {done['__delitem__']});"
        )
        self.slot("mp_ass_subscript", "int ", "PyObject *self, PyObject *key, PyObject *value", body)

    def comparison(self, name: str) -> str:
        asked, node = self.asked(name, "&other", 1), self.prog.classes[self.type.name].node
        base = next((b for b in COMPARED_BASES if b in vars(node).get(EXTENDS, ())), None)
        if base is None or completion(self.funcs[name].node) is None:
            return asked
        return f'tt_py_as_inherited({asked}, "{base}", "{name}", self, other)'

    def equal(self) -> str:
        if "__eq__" in self.funcs:
            return self.comparison("__eq__")
        held = self.prog.classes[self.type.name]
        if not (held.by_fields and held.eq):
            return ""
        same = f"tt_py_same_{self.name}"
        taken, given = self.generated("__eq__")
        refused = f"if (!{taken}) return NULL; " if taken else ""
        values = f"&{value_of(self.type, 'self')}, &{value_of(self.type, 'other')}"
        self.functions[same] = (
            f"static PyObject *{same}(PyObject *self, PyObject *other) {{ {refused}"
            "int c = tt_py_compared(self, other); "
            f"PyObject *r = c < 0 ? NULL : c ? tt_py_equal(self, other, tt_eq_{self.name}({values})) : {UNKNOWN}; "
            f"{given} return r; }}"
        )
        return f"{same}(self, other)"

    def compared(self) -> None:
        equal = self.equal()
        cases = [f"case Py_EQ: return {equal};"] if equal else []
        if equal and "__ne__" not in self.funcs:
            cases.append(f"case Py_NE: return tt_py_unequal({equal});")
        cases += [f"case {op}: return {self.comparison(name)};" for name, op in ORDERS.items() if name in self.funcs]
        if self.prog.classes[self.type.name].order:
            other = {name: twin for name, twin in MIRRORED.items() if name not in self.funcs}
            cases += [f"case {ORDERS[name]}: return {self.mirrored(twin)};" for name, twin in other.items()]
        if not cases:
            return
        body = f"switch (op) {{ {' '.join(cases)} default: return {UNKNOWN}; }}"
        self.slot("tp_richcompare", "PyObject *", "PyObject *self, PyObject *other, int op", body)

    def hashed(self) -> None:
        cls = self.prog.classes[self.type.name]
        generated = cls.by_fields and cls.eq
        rules = self.prog.class_rules.get(self.type.name)
        if rules is not None and rules.key:
            found = f"Py_hash_t h = tt_pyhash_{self.name}(&{value_of(self.type, 'self')}); return h == -1 ? -2 : h;"
            self.slot("tp_hash", "Py_hash_t ", "PyObject *self", found)
        elif generated and cls.frozen:
            self.hash_of_fields()
        elif generated or "__eq__" in self.funcs:
            self.table["tp_hash"] = "PyObject_HashNotImplemented"
        elif "tp_richcompare" in self.table:
            self.table["tp_hash"] = "tt_py_identity"

    def hash_of_fields(self) -> None:
        fields = self.fields_without(self.prog.classes[self.type.name].uncompared)
        items = self.field_items("hashed", fields)
        body = (
            f"tt_py_one_nan = true; PyObject *items = {items}(self); tt_py_one_nan = false; "
            "Py_hash_t h = items ? PyObject_Hash(items) : -1; "
            "Py_XDECREF(items); return h;"
        )
        self.slot("tp_hash", "Py_hash_t ", "PyObject *self", body)

    def rows(self) -> list[str]:
        named = [f for name, f in self.funcs.items() if name in LOOKED_UP]
        return [special_row(f) for f in named]

    def stepped(self) -> None:
        if "__next__" in self.funcs:
            self.slot("tp_iternext", "PyObject *", "PyObject *self", f"return {self.asked('__next__')};")
        if "__iter__" in self.funcs and RETURNS_SELF in vars(self.funcs["__iter__"].node):
            self.table["tp_iter"] = "PyObject_SelfIter"


def iterates(prog: Program, t: ClassT) -> bool:
    begin = special_methods(prog, t).get("__iter__")
    return t.name in prog.walked or (begin is not None and RETURNS_SELF not in vars(begin.node))


def walker(m: str, state: str, exclusive: bool, held: tuple[str, str], start: str) -> list[str]:
    walk, (taken, given) = f"tt_py_walk_{m}", held
    refused = f"if (!{taken}) {{ tt_py_release(o); return NULL; }} " if taken else ""
    return [
        f"typedef struct {{ tt_py_object head; tt_py_object *owner; {state} }} {walk};",
        f"static PyTypeObject *tt_py_walker_{m};",
        f"static PyObject *tt_py_iter_{m}(PyObject *self) {{ tt_py_object *o = (tt_py_object *)self; "
        f"if (!tt_py_borrow(o, {str(exclusive).lower()})) return NULL; {refused}"
        f"{walk} *w = ({walk} *)tt_py_alloc(tt_py_walker_{m}, sizeof *w); "
        f"if (!w) {{ {given} tt_py_release(o); return NULL; }} w->owner = (tt_py_object *)Py_NewRef(self); "
        f"{start} tt_py_rested(o); {resting(given)} return tt_py_made(&w->head); }}",
        f"static void tt_py_walked_{m}({walk} *w) {{ if (!w->owner) return; {lapsing(given)} "
        "tt_py_lapse(w->owner); Py_CLEAR(w->owner); }",
    ]


def list_walker(prog: Program, t: ClassT, item: Type, seen: str) -> list[str]:
    m, held = mangle(t), f"{value_of(t, 'o')}.f_{prog.walked[t.name]}"
    step = (
        f"tt_py_object *o = w->owner; if (!o) return NULL; "
        f"if (w->at >= {held}.len) {{ tt_py_walked_{m}(w); return NULL; }} "
        "int64_t at = w->at++; if (!tt_py_borrow(o, false)) return NULL; Py_INCREF(o); "
        f"PyObject *made = {to_python(item, f'&{held}.data[at]')}; tt_py_release(o); Py_DECREF(o); return made;"
    )
    return [*walker(m, "int64_t at;", False, ("", ""), "w->at = 0;"), *walker_steps(m, step, "", seen)]


def generator_walker(prog: Program, t: ClassT, uses: ModuleUses, seen: str) -> list[str]:
    m, func = mangle(t), special_methods(prog, t)["__iter__"]
    made = func.ret
    assert isinstance(made, IterT)
    mode, value = func.params[0].mode, f"&{value_of(t, 'self')}"
    lent = f"tt_copy_{m}({value})" if mode is Mode.OWN else value
    start = f"w->running = false; w->g = {c_function(func.name)}({lent});"
    state = f"bool running; {ctype(made)} g;"
    held = uses.around([func.name], lasting=True)
    steps = generator_steps(made, m, f"{seen} {uses.visits.see(made, '&w->g')}".strip())
    return [*walker(m, state, mode is Mode.INOUT, held, start), *within(steps, uses.holds_library([func.name]))]


def iterator_class(prog: Program, t: ClassT, uses: ModuleUses) -> list[str]:
    walked = walked_items(prog, t)
    seen = see_object("(PyObject *)w->owner") if uses.visits.holds(t) else ""
    return generator_walker(prog, t, uses, seen) if walked is None else list_walker(prog, t, walked, seen)
