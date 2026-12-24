from dataclasses import dataclass

from typethon.codegen.c_names import c_function, ctype, mangle
from typethon.codegen.exports import special_methods, walked_items
from typethon.codegen.generators import DONE, resume_function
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
from typethon.codegen.python_values import to_python, value_of
from typethon.codegen.values import drop
from typethon.middle.program import Func, Program
from typethon.middle.special import BINARY, REFLECTED, RETURNS_SELF, reached_classes, reached_types
from typethon.middle.types import BoxFnT, ClassT, IterT, Mode, Type, is_copy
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
}
ORDERS = {"__lt__": "Py_LT", "__le__": "Py_LE", "__gt__": "Py_GT", "__ge__": "Py_GE"}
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
        return Entry(plain.head, f'if (!tt_py_leaving("{func.name}", args, nargs, kw, given)) return NULL;')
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
        if not self.prog.classes[self.type.name].dataclass or "__repr__" in self.funcs:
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

    def shown_by_python(self) -> None:
        names = ", ".join(f'"{name}"' for name in self.prog.classes[self.type.name].fields)
        body = (
            f"static const char *const names[] = {{{names}}}; "
            f'return tt_py_shown(self, "{self.type.name}", names, {self.field_items()});'
        )
        self.slot("tp_repr", "PyObject *", "PyObject *self", body)

    def field_items(self) -> str:
        name = f"tt_py_items_{self.name}"
        value, fields = value_of(self.type, "self"), self.prog.classes[self.type.name].fields
        items = " ".join(
            f"if (ok) {{ PyObject *v = {to_python(ft, f'&{value}.f_{field}')}; ok = v != NULL; "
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

    def equal(self) -> str:
        if "__eq__" in self.funcs:
            return self.asked("__eq__", "&other", 1)
        if not self.prog.classes[self.type.name].dataclass:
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
        cases = [f"case Py_EQ: return {equal}; case Py_NE: return tt_py_unequal({equal});"] if equal else []
        cases += [
            f"case {op}: return {self.asked(name, '&other', 1)};" for name, op in ORDERS.items() if name in self.funcs
        ]
        if not cases:
            return
        body = f"switch (op) {{ {' '.join(cases)} default: return {UNKNOWN}; }}"
        self.slot("tp_richcompare", "PyObject *", "PyObject *self, PyObject *other, int op", body)

    def hashed(self) -> None:
        cls = self.prog.classes[self.type.name]
        if cls.dataclass and cls.frozen:
            self.hash_of_fields()
        elif cls.dataclass or "__eq__" in self.funcs:
            self.table["tp_hash"] = "PyObject_HashNotImplemented"
        elif "tp_richcompare" in self.table:
            self.table["tp_hash"] = "tt_py_identity"

    def hash_of_fields(self) -> None:
        body = (
            f"PyObject *items = {self.field_items()}(self); Py_hash_t h = items ? PyObject_Hash(items) : -1; "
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


def iterator_type(t: ClassT) -> str:
    return f"tt_py_walker_{mangle(t)}"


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
        f"{start} return (PyObject *)w; }}",
        f"static void tt_py_walked_{m}({walk} *w) {{ if (!w->owner) return; {given} "
        "tt_py_release(w->owner); Py_CLEAR(w->owner); }",
    ]


def walker_steps(m: str, step: str, leave: str) -> list[str]:
    own = f"tt_py_walk_{m} *w = (tt_py_walk_{m} *)self;"
    return [
        f"static PyObject *tt_py_step_{m}(PyObject *self) {{ {own} {step} }}",
        f"static void tt_py_leave_{m}(PyObject *self) {{ {own} {leave}tt_py_walked_{m}(w); tt_py_free(self); }}",
        f"static PyType_Slot tt_py_walk_slots_{m}[] = {{{{Py_tp_iter, (void *)PyObject_SelfIter}}, "
        f"{{Py_tp_iternext, (void *)tt_py_step_{m}}}, {{Py_tp_dealloc, (void *)tt_py_leave_{m}}}, {{0, NULL}}}};",
        f'static PyType_Spec tt_py_walk_spec_{m} = {{"generator", sizeof(tt_py_walk_{m}), 0, '
        f"Py_TPFLAGS_DEFAULT | Py_TPFLAGS_DISALLOW_INSTANTIATION, tt_py_walk_slots_{m}}};",
    ]


def list_walker(prog: Program, t: ClassT, item: Type) -> list[str]:
    m, held = mangle(t), f"{value_of(t, 'w->owner')}.f_{prog.walked[t.name]}"
    step = (
        f"if (!w->owner) return NULL; if (w->at >= {held}.len) {{ tt_py_walked_{m}(w); return NULL; }} "
        f"int64_t at = w->at++; return {to_python(item, f'&{held}.data[at]')};"
    )
    return [*walker(m, "int64_t at;", False, ("", ""), "w->at = 0;"), *walker_steps(m, step, "")]


def generator_walker(prog: Program, t: ClassT, uses: ModuleUses) -> list[str]:
    m, func = mangle(t), special_methods(prog, t)["__iter__"]
    made = func.ret
    assert isinstance(made, IterT)
    item, mode, value = made.item, func.params[0].mode, f"&{value_of(t, 'self')}"
    lent = f"tt_copy_{m}({value})" if mode is Mode.OWN else value
    unused = "" if is_copy(item) else drop(item, "&item")
    step = (
        'if (w->running) PyErr_SetString(PyExc_ValueError, "generator already executing"); '
        "if (w->running || !w->owner) return NULL; w->running = true; "
        f"{ctype(item)} item = {resume_function(made)}(&w->g, false); w->running = false; "
        f"if (tt_unwinding || w->g.state == {DONE}) {{ tt_py_walked_{m}(w); "
        "return tt_unwinding ? tt_py_raise() : NULL; } "
        f"PyObject *o = {to_python(item, '&item')}; {unused} return o;"
    )
    leave = f"tt_py_held held = tt_py_hold(); if (w->owner) tt_drop_{mangle(made)}(&w->g); tt_py_unhold(held); "
    start = f"w->running = false; w->g = {c_function(func.name)}({lent});"
    state = f"bool running; {ctype(made)} g;"
    return [
        *walker(m, state, mode is Mode.INOUT, uses.around([func.name]), start),
        *walker_steps(m, step, leave),
    ]


def iterator_class(prog: Program, t: ClassT, uses: ModuleUses) -> list[str]:
    walked = walked_items(prog, t)
    return generator_walker(prog, t, uses) if walked is None else list_walker(prog, t, walked)
