import ast
from collections.abc import Callable, Container
from dataclasses import dataclass, replace

from typethon.codegen.c_names import c_function, crossing_name, ctype, mangle
from typethon.codegen.callables import boxed_closures
from typethon.codegen.emit_program import Glue, generate
from typethon.codegen.exports import (
    Crossing,
    called_by,
    copied_fields,
    exported,
    field_types,
    initializer,
    methods,
    plain_value,
    setters,
    shown_fields,
)
from typethon.codegen.headers import EXTENSION, HOSTED, SHELLS, CProgram, header
from typethon.codegen.intrinsics import c_string
from typethon.codegen.module_uses import ModuleUses
from typethon.codegen.outside_objects import makers, makers_source
from typethon.codegen.python_annotations import Annotations, clashes, known_to, nameable, names_read
from typethon.codegen.python_calls import (
    Entry,
    arguments,
    assigner,
    assigner_function,
    binding,
    bound_by_dict,
    class_constants,
    doc_text,
    getter_function,
    getter_row,
    method_row,
    text_signature,
    wrapper,
)
from typethon.codegen.python_coroutines import host_uses, turned
from typethon.codegen.python_errors import adopted, error_homes, exception_types, key_makers, lost_keys
from typethon.codegen.python_functions import python_functions
from typethon.codegen.python_iterators import COLLECTED, deallocator, walker_added
from typethon.codegen.python_shells import Shells
from typethon.codegen.python_values import converters, dropped, from_python, running, to_python, value_of
from typethon.codegen.python_visits import reach_function
from typethon.codegen.raised_classes import raised_class, raisers
from typethon.codegen.shelves import BundleShelf, Shelf
from typethon.codegen.special_slots import Slots, iterates, iterator_class
from typethon.codegen.values import drop
from typethon.middle.function_names import INIT, MADE_FROM, WRITTEN_IN
from typethon.middle.library import Libraries
from typethon.middle.program import Class, Func, Program, field_params
from typethon.middle.special import CLASS_ANNOTATED, MANAGES, frozen_field
from typethon.middle.types import ClassT, IterT, Type, show
from typethon.mir.body import Body
from typethon.syntax.astutil import tree_text
from typethon.syntax.declarations import field_name
from typethon.syntax.statements import written_doc

PRELUDE = "#define PY_SSIZE_T_CLEAN\n#include <Python.h>\n#include <frameobject.h>\n#define TT_MODULE\n"


def field_default(cls: Class, name: str, value: Callable[[ast.expr], str], made: str) -> str:
    parts: list[str] = []
    if name in cls.defaults:
        parts.append(f"default={value(cls.defaults[name])}")
    if name in cls.factories:
        parts.append(f"default_factory=lambda: {value(cls.factories[name])}")
    if name in cls.keyword_only:
        parts.append("kw_only=True")
    if len(parts) == 1 and name in cls.defaults:
        return f" = {value(cls.defaults[name])}"
    return f" = {made}field({', '.join(parts)})" if parts else ""


def dataclass_decorator(cls: Class, described: bool) -> str:
    options = [*(["frozen=True"] if cls.frozen else []), *(["order=True"] if cls.order and described else [])]
    return f"dataclass({', '.join(options)})" if options else "dataclass"


def dataclass_import(prog: Program, classes: list[ClassT]) -> list[str]:
    described = [prog.classes[t.name] for t in classes if prog.classes[t.name].dataclass]
    uses_field = any(cls.factories or cls.keyword_only for cls in described)
    imported = "dataclass, field" if uses_field else "dataclass"
    return [f"from dataclasses import {imported}"] if described else []


def class_body(fields: list[str], calls: list[str]) -> list[str]:
    return [*fields, *([""] if fields and calls else []), *calls]


def doc_lines(doc: str | None) -> list[str]:
    return [f"    {doc!r}"] if doc else []


@dataclass(frozen=True)
class Spelling:
    value: Callable[[ast.expr], str]
    typed: Callable[[Type], str] = show
    made: str = ""


def dataclass_source(prog: Program, t: ClassT, spelling: Spelling, calls: list[str]) -> str:
    cls, made = prog.classes[t.name], spelling.made
    fields = [
        f"    {n}: {spelling.typed(ft)}{field_default(cls, n, spelling.value, made)}"
        for n, ft in shown_fields(cls).items()
    ]
    docs = doc_lines(written_doc(cls.node)) if made else []
    body = [*docs, *(class_body(fields, calls) or ["    pass"])]
    return "\n".join(
        [*([f"@{made}{dataclass_decorator(cls, bool(made))}"] if cls.dataclass else []), f"class {t.name}:", *body]
    )


def record_source(prog: Program, name: str, spelling: Spelling) -> str:
    def field_line(field: str, t: Type, default: ast.expr | None) -> str:
        given = "" if default is None else f" = {spelling.value(plain_value(default, [t]))}"
        return f"    {field}: {spelling.typed(t)}{given}"

    t, defaults = prog.records[name]
    head = f"class {name}({spelling.made}NamedTuple):"
    return "\n".join([head, *doc_lines(prog.docs[name]), *map(field_line, t.names, t.elems, defaults)])


def records_call(within: str, source: str, names: list[str], slots: str, flags: str) -> str:
    listed = ", ".join(f'"{name}"' for name in names)
    given = f"{c_string(source)[0]}, (const char *[]){{{listed}}}, {slots}, {flags}, {len(names)}"
    return f" || !tt_py_records({within}, {given})"


def class_objects(crossing: Crossing) -> dict[str, str]:
    return {t.name: f"(PyObject *)tt_py_type_{mangle(t)}" for t in crossing.classes}


def record_objects(prog: Program) -> dict[str, str]:
    return {name: f"tt_py_record_{mangle(t)}" for name, (t, _) in prog.records.items()}


def opening(postponed: bool) -> list[str]:
    return ["from __future__ import annotations"] if postponed else []


def names_put(prog: Program, at: str, read: list[str]) -> str:
    return f" || !tt_py_put_names({at}, {c_string(chr(10).join(read))[0]})" if prog.postponed and read else ""


def records_made(prog: Program, crossing: Crossing, shelf: Shelf) -> str:
    objects, made = class_objects(crossing), ""
    for at, names in shelf.grouped([(name, name) for name in prog.records]):
        made += records_at(prog, shelf, at, names, objects)
        objects |= {name: record_objects(prog)[name] for name in names}
    return made


def records_at(prog: Program, shelf: Shelf, at: str, names: list[str], objects: dict[str, str]) -> str:
    types = [t for name in names for t in prog.records[name][0].elems]
    known, postponed, read = {*objects}, prog.postponed or clashes(prog, names, types), names_read(types)
    annotations = Annotations(known, postponed)
    spelling = Spelling(tree_text, annotations.field, "made__")
    lines = [*opening(postponed), "from typing import NamedTuple as made__NamedTuple", *read]
    for name in names:
        source = record_source(prog, name, spelling)
        lines += [*annotations.taken(), source]
        known.add(name)
    slots = ", ".join(f"&{record_objects(prog)[name]}" for name in names)
    flags = ", ".join(str(int(shelf.shows(name))) for name in names)
    within = f"{at}, {known_to(types, objects)}"
    made = records_call(within, "\n".join(lines), names, f"(PyObject **[]){{{slots}}}", f"(const int[]){{{flags}}}")
    return names_put(prog, at, read) + made


def constants_made(prog: Program, shelf: Shelf) -> str:
    names = shelf.constant_names(list(prog.constants))
    values = [plain_value(value, [t]) for t, value in prog.constants.values()]
    source = "\n".join(f"{name} = {tree_text(value)}" for name, value in zip(names, values, strict=True))
    return records_call("m, NULL", source, names, *shelf.constant_slots(len(names))) if names else ""


def described(prog: Program, crossing: Crossing, shelf: Shelf) -> str:
    classes = [(t.name, t) for t in crossing.classes if prog.classes[t.name].dataclass]
    objects = class_objects(crossing) | record_objects(prog)
    return "".join(described_at(prog, objects, at, held) for at, held in shelf.grouped(classes))


def annotated_constants(prog: Program, t: ClassT, known: Container[str]) -> dict[str, Type | None]:
    held = [f for f in prog.funcs.values() if f.owner == t.name and CLASS_ANNOTATED in vars(f.node)]
    found = {f.name.rpartition(".")[2]: f.ret if vars(f.node)[CLASS_ANNOTATED] else None for f in held}
    return {name: held for name, held in found.items() if held is None or nameable(held, known)}


def constants_told(cls: Class, constants: dict[str, str]) -> list[str]:
    fields = {name: f"{cls.name}.__annotations__[{name!r}]" for name in shown_fields(cls)}
    items = [item for item in cls.node.body if isinstance(item, ast.FunctionDef | ast.AnnAssign)]
    written = [item.name if isinstance(item, ast.FunctionDef) else field_name(item) for item in items]
    told, order = fields | constants, dict.fromkeys([*written, *fields])
    rows = ", ".join(f"{name!r}: {told[name]}" for name in order if name in told)
    return [f"{cls.name}.__annotations__ = {{{rows}}}"] if constants else []


def described_at(prog: Program, objects: dict[str, str], at: str, classes: list[ClassT]) -> str:
    fields, own = field_types(prog, classes), [t.name for t in classes]
    constants = {t.name: annotated_constants(prog, t, objects) for t in classes}
    types = [*fields, *(held for told in constants.values() for held in told.values() if held is not None)]
    unnamed = not all(nameable(t, objects) for t in types)
    annotations = Annotations(objects, prog.postponed or unnamed or clashes(prog, own, types))

    def valued(e: ast.expr) -> str:
        return tree_text(vars(e).get(MADE_FROM) or plain_value(e, fields))

    spelling, read = Spelling(valued, annotations.field, "made__"), names_read(types)
    sources = [dataclass_source(prog, t, spelling, []) for t in classes]
    for name, told in constants.items():
        shown = {constant: annotations.constant(held) for constant, held in told.items()}
        sources += constants_told(prog.classes[name], shown)
    lines = [
        *opening(annotations.postponed),
        "from dataclasses import dataclass as made__dataclass, field as made__field",
        *(["from typing import ClassVar as made__ClassVar"] if any(constants.values()) else []),
        *read,
        *annotations.lines,
        "globals().update(locals() | globals())",
        *sources,
    ]
    known = known_to([*classes, *types], objects)
    made = ", ".join(f"tt_py_type_{mangle(t)}" for t in classes)
    source = c_string("\n".join(lines))[0]
    read += ["from typing import ClassVar"] if any(constants.values()) else []
    given = f"{source}, (PyTypeObject *[]){{{made}}}, {len(classes)}"
    return f"{names_put(prog, at, read)} || !tt_py_describe({at}, {known}, {given})"


def makers_made(prog: Program, crossing: Crossing) -> str:
    if not crossing.makers:
        return ""
    source, names, slots = makers_source(prog, crossing)
    flags = ", ".join("0" for _ in names)
    return records_call("m, NULL", source, names, f"(PyObject **[]){{{', '.join(slots)}}}", f"(const int[]){{{flags}}}")


def module_values_built(prog: Program) -> list[str]:
    if INIT not in prog.funcs:
        return []
    begun = f"tt_py_loading = m; {c_function(INIT)}(); tt_py_loading = NULL;"
    return [begun, "if (tt_unwinding) { Py_DECREF(m); return tt_py_raise(); }"]


def type_added(at: str, place: str, spec: str, public: bool) -> str:
    return f" || !({place} = tt_py_add_type({at}, &{spec}, {int(public)}))"


def types_added(prog: Program, crossing: Crossing, funcs: list[Func], shelf: Shelf) -> str:
    classes = crossing.classes
    twins = [
        f' || !(tt_py_twin_{crossing_name(t)} = tt_py_twin("{twin.module}", "{twin.name}"))'
        for t, twin in crossing.twins
    ]
    held = [
        type_added(shelf.at(t.name), f"tt_py_type_{mangle(t)}", f"tt_py_spec_{mangle(t)}", shelf.shows(t.name))
        for t in classes
    ]
    called = [*funcs, *(f for t in classes for f in called_by(prog, t))]
    called += [f for c in crossing.thrown.values() for f in c.methods]
    walked = [(t.name, mangle(t)) for t in classes if iterates(prog, t)]
    walked += [(f.owner or f.name, c_function(f.name)) for f in called if isinstance(f.ret, IterT)]
    iterators = [type_added(shelf.at(name), *walker_added(m), False) for name, m in walked]
    made = [records_made(prog, crossing, shelf), described(prog, crossing, shelf)]
    made += [makers_made(prog, crossing), constants_made(prog, shelf)]
    made += [class_constants(methods(prog, t), f"(PyObject *)tt_py_type_{mangle(t)}") for t in classes]
    return "".join([*twins, *held, *iterators, *made])


@dataclass(frozen=True)
class Given:
    name: str
    prog: Program
    funcs: list[Func]
    crossing: Crossing
    uses: ModuleUses
    shells: Shells


def module_table(name: str, rows: list[str], written: str | None, apart: str = "") -> list[str]:
    table, module, doc = f"tt_py_methods{apart}", f"tt_py_module{apart}", doc_text(written)
    return [
        f"static PyMethodDef {table}[] = {{",
        *rows,
        "{NULL, NULL, 0, NULL}};",
        f"static struct PyModuleDef {module} = {{",
        f'PyModuleDef_HEAD_INIT, .m_name = "{name}", .m_doc = {doc}, .m_size = 0, .m_methods = {table}}};',
    ]


def first_steps(name: str, prog: Program, crossing: Crossing) -> list[str]:
    return [
        f"static PyObject *tt_py_exceptions[{len(prog.exceptions) + 1}];",
        adopted(prog),
        *raisers(prog, crossing.thrown),
        f"PyMODINIT_FUNC PyInit_{name.rpartition('.')[2]}(void) {{",
        "static PyObject *made;",
        f'if (!tt_py_only_interpreter("{name}")) return NULL;',
        "if (made) return Py_NewRef(made);",
        "static bool forks;",
        "if (!forks && !(forks = tt_py_after_fork())) return NULL;",
        "tt_out_sink = tt_py_write; tt_out_emptied = tt_py_flush; tt_out_has = tt_py_stdout_has;",
        "tt_same_origin = tt_py_same_callable;",
        "tt_py_user_errors = tt_py_exceptions; tt_py_adopted = tt_py_from_library;",
        "tt_py_homes = tt_py_error_homes; tt_py_keys = tt_py_lost_keys;",
        *(["tt_py_user_thrown = tt_py_raisers; tt_py_user_readers = tt_py_readers;"] if crossing.thrown else []),
        "PyObject *m = PyModule_Create(&tt_py_module);",
    ]


def things_made(prog: Program, crossing: Crossing, funcs: list[Func], shelf: Shelf) -> str:
    return f"!tt_py_find_group(){types_added(prog, crossing, funcs, shelf)}{exception_types(prog, crossing, shelf)}"


def managers(funcs: list[Func]) -> list[tuple[int, int]]:
    return [(k, int(vars(f.node)[MANAGES])) for k, f in enumerate(funcs) if MANAGES in vars(f.node)]


def managers_shown(funcs: list[Func], shelf: Shelf) -> str:
    plain = shelf.functions(funcs)
    held = [(funcs[k].name, gives) for k, gives in managers(funcs)]
    return "".join(f' || !tt_py_show_managed(m, "{name}", {plain[name]}, {gives})' for name, gives in held)


def module_init(given: Given) -> list[str]:
    name, prog, funcs, crossing = given.name, given.prog, given.funcs, given.crossing
    shelf = Shelf(prog, name)
    made = things_made(prog, crossing, funcs, shelf) + managers_shown(funcs, shelf) + given.shells.made(funcs)
    return [
        *module_table(name, [*map(method_row, funcs)], prog.docs[""]),
        *first_steps(name, prog, crossing),
        f"if (!m || {made}) {{ Py_XDECREF(m); return NULL; }}",
        *module_values_built(prog),
        *shells_filled(given),
        "made = Py_NewRef(m); return m; }",
    ]


def shells_filled(given: Given) -> list[str]:
    calls = [*given.shells.filled(), *given.shells.shows(given.funcs, True)]
    return [f"if ({' || '.join(f'!{call}' for call in calls)}) {{ Py_DECREF(m); return NULL; }}"] if calls else []


def object_struct(t: ClassT) -> list[str]:
    m = mangle(t)
    return [
        f"typedef struct {{ tt_py_object head; {ctype(t)} v; }} tt_py_{m};",
        f"static PyTypeObject *tt_py_type_{m};",
    ]


def constructor(cls: Class, t: ClassT, head: str) -> str:
    m, params = mangle(t), field_params(cls)
    label = f"{vars(cls.node).get(WRITTEN_IN, t.name)}.__init__"
    converted, undo = arguments(label, params, [False] * len(params))
    fields = ", ".join(f"_{k + 1}" for k in range(len(params))) or "0"
    plain = not params and not cls.dataclass
    return (
        "\n    ".join(
            [
                head,
                *(["if (!tt_py_no_arguments(type, args, kw)) return NULL;"] if plain else []),
                *binding(label, params, "self", len(params)),
                bound_by_dict(0),
                *converted,
                f"tt_py_object *o = tt_py_alloc(type, sizeof(tt_py_{m}));",
                f"if (!o) {{ {' '.join(undo)} return NULL; }}",
                f"{value_of(t, 'o')} = ({ctype(t)}){{{fields}}};",
                "return tt_py_made(o);",
            ]
        )
        + "\n}"
    )


def accessors(t: ClassT, name: str, ft: Type, stored: bool) -> list[str]:
    m, field = mangle(t), f"{value_of(t, 'self')}.f_{name}"
    getter = (
        f"static PyObject *tt_py_get_{m}_{name}(PyObject *self, void *c) {{ tt_py_object *b = (tt_py_object *)self; "
        f"if (!tt_py_borrow(b, false)) return NULL; PyObject *r = {running(ft, to_python(ft, '&' + field))}; "
        "tt_py_release(b); return r; }"
    )
    if not stored:
        return [getter]
    replaced = dropped([(ft, "&old")])
    kept = f"{ctype(ft)} old = {field}; " if replaced else ""
    return [
        getter,
        f"static int tt_py_set_{m}_{name}(PyObject *self, PyObject *value, void *c) {{ "
        f'tt_py_object *b = (tt_py_object *)self; const tt_py_at at = {{.name = "{t.name}.{name}"}}; {ctype(ft)} v; '
        f"if (!tt_py_undeletable(value) || !{from_python(ft, '&at', 'value', '&v')}) return -1; "
        f"if (!tt_py_borrow(b, true)) {{ {dropped([(ft, '&v')])} return -1; }} "
        f"{kept}{field} = v; tt_py_release(b); {replaced} return 0; }}",
    ]


def constructed(init: Func, body: Body, m: str, uses: ModuleUses) -> str:
    head = f"static PyObject *tt_py_new_{m}(PyTypeObject *type, PyObject *args, PyObject *kw) {{"
    return wrapper(init, body, uses, Entry(head, bound_by_dict(0)))


def started(t: ClassT) -> list[str]:
    m, params = mangle(t), "PyObject *args, PyObject *kw"
    return [
        f"static PyObject *tt_py_make_{m}(PyTypeObject *type, {params}) {{ "
        f"return tt_py_start_with(tt_py_new_{m}(type, args, kw), args, kw); }}",
        f"static int tt_py_init_{m}(PyObject *self, {params}) {{ "
        "if (tt_py_starts(self, args, kw)) return 0; "
        f"PyObject *made = tt_py_new_{m}(Py_TYPE(self), args, kw); if (!made) return -1; "
        "bool ok = tt_py_borrow((tt_py_object *)self, true); "
        f"if (ok) {{ {ctype(t)} old = {value_of(t, 'self')}; {value_of(t, 'self')} = {value_of(t, 'made')}; "
        f"{value_of(t, 'made')} = old; tt_py_release((tt_py_object *)self); }} Py_DECREF(made); return ok ? 0 : -1; }}",
    ]


def field_row(m: str, name: str, setter: str) -> str:
    return f'{{"{name}", tt_py_get_{m}_{name}, {setter}, NULL, NULL}},'


class PythonClass:
    def __init__(self, prog: Program, t: ClassT, bodies: dict[str, Body], uses: ModuleUses) -> None:
        self.type, self.name, self.described = t, mangle(t), prog.classes[t.name]
        self.init = initializer(prog, t)
        self.uses, self.bodies = uses, bodies
        self.slots = Slots(prog, t, uses, bodies)
        self.collected = uses.visits.holds(t)
        self.getters = [f for f in methods(prog, t) if f.decorator == "property"]
        self.calls = [f for f in methods(prog, t) if f not in self.getters]
        self.setters = setters(prog, t)

    def stored(self, name: str) -> bool:
        kept = name in self.described.read_only or frozen_field(self.slots.prog.classes, self.type.name, name)
        return not kept and name not in self.setters

    def setter(self, name: str) -> str:
        if name in self.setters:
            return assigner(self.setters[name])
        return f"tt_py_set_{self.name}_{name}" if self.stored(name) else "NULL"

    def constructors(self) -> list[str]:
        params = "PyObject *args, PyObject *kw"
        if self.init is None:
            head = f"static PyObject *tt_py_new_{self.name}(PyTypeObject *type, {params}) {{"
            return [constructor(self.described, self.type, head)]
        made = constructed(self.init, self.bodies[self.init.name], self.name, self.uses)
        if copied_fields(self.described) is None:
            return [made]
        restore = (
            f"static PyObject *tt_py_restore_{self.name}(PyObject *cls, {params}) {{ "
            "PyTypeObject *type = (PyTypeObject *)cls;"
        )
        return [made, constructor(self.described, self.type, restore)]

    def rows(self) -> list[str]:
        rows, copied = [*map(method_row, self.calls), *self.slots.rows()], copied_fields(self.described)
        if self.init is not None and copied is not None:
            rows.append(
                f'{{"_typethon_restore", (PyCFunction)(void (*)(void))tt_py_restore_{self.name}, '
                "METH_VARARGS | METH_KEYWORDS | METH_CLASS, NULL},"
            )
        if "__reduce__" not in self.slots.funcs:
            rows.append(f'{{"__reduce__", tt_py_reduce_{self.name}, METH_NOARGS, NULL}},')
        return rows

    def reduced(self) -> str:
        copied = copied_fields(self.described)
        made = "tt_py_uncopied(self)"
        rules = self.slots.prog.class_rules.get(self.type.name)
        if rules is not None and rules.key and self.init is not None:
            given = [f'PyObject_GetAttrString(self, "{p.name}")' for p in self.init.params]
            made = f'tt_py_reduced(self, 0, Py_BuildValue("({"N" * len(given)})", {", ".join(given)}))'
        elif copied is not None:
            made = f"tt_py_reduced(self, {int(self.init is not None)}, {self.slots.field_items('held', copied)}(self))"
        return f"static PyObject *tt_py_reduce_{self.name}(PyObject *self, PyObject *unused) {{ return {made}; }}"

    def table(self) -> str:
        m, params = self.name, self.init.params if self.init else field_params(self.described)
        slots = {
            "tp_new": f"tt_py_make_{m}",
            "tp_init": f"tt_py_init_{m}",
            "tp_dealloc": f"tt_py_dealloc_{m}",
            "tp_free": "tt_py_memory",
            "tp_doc": text_signature(self.type.name, [], params, written_doc(self.described.node)),
            "tp_getset": f"tt_py_fields_{m}",
            "tp_methods": f"tt_py_methods_{m}",
            **self.slots.table,
            **({"tp_traverse": f"tt_py_traverse_{m}", "tp_clear": f"tt_py_clear_{m}"} if self.collected else {}),
        }
        rows = " ".join(f"{{Py_{slot}, (void *){given}}}," for slot, given in slots.items())
        return f"static PyType_Slot tt_py_slots_{m}[] = {{{rows} {{0, NULL}}}};"

    def visited(self) -> list[str]:
        m, seen = self.name, self.uses.visits.see(self.type, f"&{value_of(self.type, 'self')}")
        cleared = f"static int tt_py_clear_{m}(PyObject *self) {{ return tt_py_cleared(self, tt_py_reach_{m}); }}"
        return [*reach_function(m, seen), cleared] if self.collected else []

    def source(self) -> str:
        m, fields = self.name, shown_fields(self.described)
        reduced = [] if "__reduce__" in self.slots.funcs else [self.reduced()]
        rows = [field_row(m, n, self.setter(n)) for n in fields]
        rows += [getter_row(f, self.setters) for f in self.getters]
        plain = [*self.getters, *self.calls, *self.setters.values()]
        return "\n".join(
            [
                *self.constructors(),
                *started(self.type),
                *(line for n, ft in fields.items() for line in accessors(self.type, n, ft, self.stored(n))),
                *(wrapper(f, self.bodies[f.name], self.uses) for f in plain),
                *self.slots.wrappers,
                *map(getter_function, self.getters),
                *map(assigner_function, self.setters.values()),
                *self.slots.functions.values(),
                *reduced,
                f"static PyMethodDef tt_py_methods_{m}[] = {{{' '.join(self.rows())} {{NULL, NULL, 0, NULL}}}};",
                f"static PyGetSetDef tt_py_fields_{m}[] = {{{' '.join(rows)} {{NULL, NULL, NULL, NULL, NULL}}}};",
                deallocator(f"tt_py_dealloc_{m}", drop(self.type, f"&{value_of(self.type, 'self')}"), self.collected),
                *self.visited(),
                self.table(),
                f'static PyType_Spec tt_py_spec_{m} = {{"{self.type.name}", sizeof(tt_py_{m}), 0, '
                f"Py_TPFLAGS_DEFAULT{f' | {COLLECTED}' if self.collected else ''}, tt_py_slots_{m}}};",
            ]
        )


def extension_source(
    prog: Program,
    bodies: list[Body],
    name: str,
    libraries: Libraries,
    opened: Callable[[Given], list[str]] | None = None,
) -> CProgram:
    funcs = exported(prog)
    by_name, uses = {body.name: body for body in bodies}, ModuleUses(prog, bodies, libraries)
    crossing = Crossing(prog, funcs, closures=boxed_closures(bodies))
    lost = lost_keys(prog, bodies, crossing)
    twins = dict.fromkeys(twin.header for _, twin in crossing.twins if twin.header)
    glue = [*map(header, (*EXTENSION, *([SHELLS] if crossing.shown else []), *twins)), *uses.declared()]
    glue += [header(HOSTED), *host_uses(*uses.around(turned(prog)))] if prog.hosted else []
    glue += [line for t in crossing.classes for line in object_struct(t)]
    glue += [f"static PyObject *tt_py_record_{mangle(t)};" for t, _ in prog.records.values()]
    glue += [f"static PyObject *tt_py_twin_{crossing_name(t)};" for t, _ in crossing.twins]
    heads, functions = python_functions(crossing.types)
    glue += [*heads, *converters(crossing.types), *functions]
    before = len(glue)
    glue += [wrapper(f, by_name[f.name], uses) for f in funcs]
    for t in crossing.classes:
        glue += iterator_class(prog, t, uses) if iterates(prog, t) else []
        glue.append(PythonClass(prog, t, by_name, uses).source())
    glue += makers(crossing)
    glue += [line for c in crossing.thrown.values() for line in raised_class(c, by_name, uses)]
    shelf = BundleShelf(prog, name) if opened else Shelf(prog, name)
    shells = Shells(crossing, shelf, libraries.pure)
    glue += shells.source(funcs, by_name, uses)
    glue[before:before] = uses.visits.definitions()
    glue += [error_homes(libraries), *key_makers(lost)]
    glue += (opened or module_init)(Given(name, prog, funcs, crossing, uses, shells))
    made = generate(prog, bodies, libraries, Glue(glue, uses.guards(), uses.lent, set(crossing.shown)))
    defined = f"#define TT_PY_WORDS {uses.words()}\n" + ("#define TT_HOSTED\n" if prog.hosted else "")
    return replace(made, text=PRELUDE + defined + made.text)
