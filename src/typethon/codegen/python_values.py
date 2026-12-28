from typethon.codegen.c_definitions import prototype
from typethon.codegen.c_names import crossing_name, ctype, mangle
from typethon.codegen.callables import block_type
from typethon.codegen.enums import text_arrays
from typethon.codegen.exports import FROM_PYTHON, mirrored, outside_name, twin_of
from typethon.codegen.intrinsics import c_string, constant
from typethon.codegen.values import drop, live_entry, variants
from typethon.middle.callables import gives_future
from typethon.middle.types import (
    BOOL,
    BYTES,
    FLOAT,
    INT,
    JSONV,
    STR,
    BoxFnT,
    ClassT,
    DictT,
    EitherT,
    FnT,
    FrozenSetT,
    ListT,
    LitT,
    NamedT,
    NewT,
    OptT,
    PythonTwin,
    SetT,
    TupleT,
    Type,
    UnionT,
    VarTupleT,
    is_copy,
    refinements,
    runtime_class,
)

PY_CHECKS = {
    "int": "PyLong_Check({})",
    "bool": "PyBool_Check({})",
    "str": "PyUnicode_Check({})",
    "bytes": "PyBytes_Check({})",
    "list": "PyList_Check({})",
    "dict": "PyDict_Check({})",
    "set": "PySet_Check({})",
    "frozenset": "PyFrozenSet_Check({})",
    "tuple": "PyTuple_Check({})",
}
TO_PYTHON: dict[Type, str] = {
    INT: "PyLong_FromLongLong(*{v})",
    FLOAT: "PyFloat_FromDouble(*{v})",
    BOOL: "PyBool_FromLong(*{v})",
    STR: "PyUnicode_DecodeUTF8(({v})->ptr, ({v})->len, NULL)",
    BYTES: "PyBytes_FromStringAndSize(({v})->ptr, ({v})->len)",
}


EQUAL_ITEM = "equal to another item"


def value_of(t: ClassT, obj: str) -> str:
    return f"((tt_py_{mangle(t)} *){obj})->v"


def to_python(t: Type, v: str) -> str:
    if t in TO_PYTHON and twin_of(t) is None:
        return TO_PYTHON[t].format(v=v)
    return f"tt_py_of_{crossing_name(t)}({v})"


def filled(setter: str, index: str, item: str) -> str:
    return f"x = {item}; if (!x) {{ Py_DECREF(r); return NULL; }} {setter}(r, {index}, x); "


def created(make: str, fill: str, result: str = "r") -> str:
    return f"PyObject *r = {make}, *x; if (!r) return NULL; {fill}return {result};"


def either_to_python(t: OptT | UnionT) -> str:
    if isinstance(t, OptT):
        return f"if (!v->has) return Py_NewRef(Py_None); return {to_python(t.inner, f'tt_val_{mangle(t)}(v)')};"

    def given(e: Type, name: str) -> str:
        return f"return {to_python(e, '&v->' + name)};"

    return variants(t, given, "v->tag")


def twin_to_python(t: Type, twin: PythonTwin) -> str:
    if twin.text_class:
        return f"return tt_py_made_of_text(tt_py_twin_{crossing_name(t)}, v);"
    return f"return tt_py_twin_of_{mangle(t)}(v, tt_py_twin_{crossing_name(t)});"


def twin_shown(t: Type, twin: PythonTwin) -> str:
    return outside_name(t) if isinstance(t, EitherT) else twin.shown or twin.name


def twin_from_python(t: Type, twin: PythonTwin) -> str:
    refused = f'if (!{admits(t, "o")}) return tt_py_wrong(at, "{twin_shown(t, twin)}", o);'
    made = f"tt_py_twin_into_{mangle(t)}(at, o, tt_py_twin_{crossing_name(t)}, out)"
    return f"{refused} return {'tt_py_path_of(at, o, out)' if twin.text_class else made};"


def object_to_python(t: ClassT) -> str:
    return (
        f"tt_py_object *o = tt_py_alloc(tt_py_type_{mangle(t)}, sizeof(tt_py_{mangle(t)})); if (!o) return NULL; "
        f"{value_of(t, 'o')} = tt_copy_{mangle(t)}(v); "
        "if (tt_unwinding) { Py_DECREF(o); return tt_py_raise(); } return tt_py_made(o);"
    )


SHOWN = "return (*v)->origin ? Py_NewRef((PyObject *)(*v)->origin) : (PyObject *)(*v)->shown(*v);"


def to_python_body(t: Type) -> str:
    twin = twin_of(t)
    if twin is not None:
        return twin_to_python(t, twin)
    if isinstance(t, ClassT | BoxFnT):
        return SHOWN if isinstance(t, BoxFnT) else object_to_python(t)
    return holder_to_python(t)


def holder_to_python(t: Type) -> str:
    if isinstance(t, OptT | UnionT):
        return either_to_python(t)
    if isinstance(t, DictT):
        key, value = to_python(t.key, "&v->keys.data[i]"), to_python(t.value, "&v->vals.data[i]")
        fill = (
            f"for (int64_t i = 0; i < v->keys.len; i++) if ({live_entry('&v->gone', 'i')}) {{ "
            f"PyObject *k = {key}; x = k ? {value} : NULL; "
            "int bad = !x || PyDict_SetItem(r, k, x) < 0; Py_XDECREF(k); Py_XDECREF(x); "
            "if (bad) { Py_DECREF(r); return NULL; } } "
        )
        return created("PyDict_New()", fill)
    if isinstance(t, SetT):
        return set_to_python(t)
    if isinstance(t, ListT):
        api = sequence_api(t)
        fill = filled(f"{api}_SET_ITEM", "i", to_python(t.elem, "&v->data[i]"))
        return created(f"{api}_New(v->len)", f"for (int64_t i = 0; i < v->len; i++) {{ {fill}}} ")
    assert isinstance(t, TupleT)
    fills = [filled("PyTuple_SET_ITEM", str(k), to_python(e, f"&v->f{k}")) for k, e in enumerate(t.elems)]
    result = f"tt_py_record(tt_py_record_{mangle(t)}, r)" if isinstance(t, NamedT) else "r"
    return created(f"PyTuple_New({len(t.elems)})", "".join(fills), result)


def sequence_api(t: ListT) -> str:
    return "PyTuple" if isinstance(t, VarTupleT) else "PyList"


def literal_from_python(t: LitT, at: str, o: str, out: str) -> str:
    shown = c_string(outside_name(t))[0]
    if t.name == "int":
        numbers = ", ".join(constant(v) for v in t.values)
        return f"tt_py_literal_int({at}, {o}, {out}, {shown}, (const int64_t[]){{{numbers}}}, {len(t.values)})"
    values, sizes = text_arrays([str(v) for v in t.values])
    return (
        f"tt_py_literal_str({at}, {o}, {out}, {shown}, (const char *const[]){values}, "
        f"(const int64_t[]){sizes}, {len(t.values)})"
    )


def from_python(t: Type, at: str, o: str, out: str) -> str:
    if isinstance(t, LitT):
        return literal_from_python(t, at, o, out)
    known = FROM_PYTHON.get(t) if twin_of(t) is None else None
    return f"{known or 'tt_py_into_' + crossing_name(t)}({at}, {o}, {out})"


def running(t: Type, crossing: str) -> str:
    plain = t in FROM_PYTHON and twin_of(t) is None
    return crossing if plain else f"TT_PY_RUNNING({crossing})"


def refined_header(types: list[Type]) -> list[str]:
    found = [r for t in types for r in refinements(t) if isinstance(r, LitT) or r.twin is None]
    names = sorted({"Literal" if isinstance(r, LitT) else "NewType" for r in found})
    made = {r.label: r.name for r in found if isinstance(r, NewT)}
    imports = [f"from typing import {', '.join(names)}"] if names else []
    return [*imports, *(f'{label} = NewType("{label}", {base})' for label, base in made.items())]


def dropped(owned: list[tuple[Type, str]]) -> str:
    return " ".join(drop(t, place) for t, place in owned if not is_copy(t) and not isinstance(t, FnT))


def from_tuple(t: TupleT) -> str:
    out = [f'if (!tt_py_tuple_of(at, "{outside_name(t)}", o, {len(t.elems)})) return 0;']
    if isinstance(t, NamedT):
        out.insert(0, f'if (!{admits(t, "o")}) return tt_py_wrong(at, "{t.name}", o);')
    for k, e in enumerate(t.elems):
        undo = dropped([(t.elems[j], f"&out->f{j}") for j in range(k)])
        item = from_python(e, f"&in{k}", f"PyTuple_GET_ITEM(o, {k})", f"&out->f{k}")
        out.append(f"tt_py_at in{k} = {{.up = at, .item = {k}}}; if (!{item}) {{ {undo} return 0; }}")
    return " ".join([*out, "return 1;"])


def ended(m: str) -> str:
    return f"if (w.failed) {{ tt_drop_{m}(&r); return 0; }} *out = r; return 1;"


def from_dict(t: DictT) -> str:
    m, undo = mangle(t), dropped([(t.key, "&key")])
    key, value = from_python(t.key, "&kat", "w.key", "&key"), from_python(t.value, "&vat", "w.item", "&val")
    twin = unlike(t.key, "&kat", "w.key", "equal to another key")
    return (
        f'if (!PyDict_Check(o)) return tt_py_wrong(at, "{outside_name(t)}", o); '
        f"{ctype(t)} r = ({ctype(t)}){{0}}; tt_py_walk w = tt_py_walk_in(at, o); "
        f"while (tt_py_next_pair(&w)) {{ {ctype(t.key)} key; {ctype(t.value)} val; "
        'tt_py_at kat = {.up = at, .step = "key", .key = w.key}, '
        'vat = {.up = at, .step = "value of key", .key = w.key}; '
        f"int ok = {key}; if (ok && !{value}) {{ {undo} ok = 0; }} if (ok) tt_put_{m}(&r, key, val); "
        "if (tt_unwinding) { tt_py_raise(); ok = 0; } "
        f"if (ok && r.used != w.at) ok = {twin}; if (!ok) tt_py_walk_stop(&w); }} "
        f"{ended(m)}"
    )


def new_set(t: SetT) -> str:
    return "PyFrozenSet_New(NULL)" if isinstance(t, FrozenSetT) else "PySet_New(NULL)"


def set_to_python(t: SetT) -> str:
    if mirrored(t.elem):
        return mirrored_set(t)
    fill = (
        "TT_EACH_LIVE(v, j) { "
        f"x = {to_python(t.elem, '&v->keys.data[j]')}; "
        "int bad = !x || PySet_Add(r, x) < 0; Py_XDECREF(x); if (bad) { Py_DECREF(r); return NULL; } } "
    )
    return created(new_set(t), fill)


def mirrored_set(t: SetT) -> str:
    item = to_python(t.elem, "&v->keys.data[j]")
    return (
        f"PyObject *r = {new_set(t)}; bool ok = r && tt_py_set_room(r, v->keys.len, v->finger); "
        "for (int64_t j = 0; ok && j < v->keys.len; j++) { if (v->live[j] == 2) ok = tt_py_set_mark(r, j); "
        f"if (v->live[j] == 1) ok = tt_py_set_put(r, j, {item}, v->hashes[j]); }} if (!ok) Py_CLEAR(r); return r;"
    )


def unlike(t: Type, at: str, o: str, why: str) -> str:
    return f'tt_py_unlike({at}, "{outside_name(t)}", {o}, "{why}")'


def from_mirrored_set(t: SetT) -> str:
    m, item = mangle(t), from_python(t.elem, "&in", "e.key", "&r.keys.data[i]")
    hashed = f"tt_shash_{m}(&r.keys.data[i]) == e.hash"
    twice = f"!tt_sprobe_{m}(&r, &r.keys.data[i], r.hashes[i], &at_first) || at_first != i"
    return (
        f"{ctype(t)} r = ({ctype(t)}){{0}}; tt_py_table s = tt_py_table_of(o); r.finger = s.finger; bool plain = true; "
        f"if (s.slots) {{ tt_stable_{m}(&r, s.slots); r.fill = s.fill; r.used = s.used; }} "
        "tt_py_at in = {.up = at}; int ok = 1; for (int64_t i = 0; ok && i < s.slots; i++) { "
        "tt_py_slot e = tt_py_slot_at(o, i); if (e.deleted) r.live[i] = 2; if (!e.key) continue; "
        f"ok = {item}; if (ok) {{ r.hashes[i] = e.hash; r.live[i] = 1; }} "
        f"if (ok && !({hashed})) ok = {unlike(t.elem, '&in', 'e.key', 'with its own __hash__')}; "
        "plain = plain && tt_py_plain(e.key); in.item++; Py_DECREF(e.key); } in.item = 0; "
        "for (int64_t i = 0; ok && !plain && i < s.slots; i++) { int64_t at_first; if (r.live[i] != 1) continue; "
        f"tt_py_slot e = tt_py_slot_at(o, i); if ({twice}) "
        f"ok = {unlike(t.elem, '&in', 'e.key', EQUAL_ITEM)}; in.item++; Py_DECREF(e.key); }} "
        f"if (!ok) {{ tt_drop_{m}(&r); return 0; }} *out = r; return 1;"
    )


def from_set(t: SetT) -> str:
    m, item = mangle(t), from_python(t.elem, "&in", "x", "&v")
    check = PY_CHECKS[runtime_class(t)].format("o")
    wrong = f'if (!{check}) return tt_py_wrong(at, "{outside_name(t)}", o); if (!tt_py_apart(at, o)) return 0; '
    each = (
        f"{ctype(t)} r = ({ctype(t)}){{0}}; PyObject *it = PyObject_GetIter(o), *x; if (!it) return 0; "
        f"for (Py_ssize_t i = 0; (x = PyIter_Next(it)); i++) {{ {ctype(t.elem)} v; "
        f"tt_py_at in = {{.up = at, .item = i}}; int ok = {item}; if (ok) tt_add_{m}(&r, v); "
        "if (tt_unwinding) { tt_py_raise(); ok = 0; } "
        f"if (ok && r.used != i + 1) ok = {unlike(t.elem, '&in', 'x', EQUAL_ITEM)}; Py_DECREF(x); "
        f"if (!ok) {{ Py_DECREF(it); tt_drop_{m}(&r); return 0; }} }} "
        f"Py_DECREF(it); if (PyErr_Occurred()) {{ tt_drop_{m}(&r); return 0; }} *out = r; return 1;"
    )
    if mirrored(t.elem):
        return f"{wrong}if (!TT_PY_SET_LAYOUT) {{ {each} }} {from_mirrored_set(t)}"
    return wrong + each


def lent(t: ClassT, at: str, o: str, exclusive: bool) -> str:
    return f'tt_py_lend({at}, {o}, tt_py_type_{mangle(t)}, "{t.name}", {"true" if exclusive else "false"})'


def admits(t: Type, o: str) -> str:
    twin = twin_of(t)
    if twin is not None:
        fits = twin.fits or f"PyObject_TypeCheck({{o}}, (PyTypeObject *)tt_py_twin_{crossing_name(t)})"
        return (f"(PyUnicode_Check({{o}}) || {fits})" if isinstance(t, EitherT) else fits).format(o=o)
    if isinstance(t, FnT | BoxFnT):
        return f"PyCallable_Check({o})"
    if isinstance(t, ClassT):
        return f"Py_IS_TYPE({o}, tt_py_type_{mangle(t)})"
    if t == FLOAT:
        return f"(PyFloat_Check({o}) || PyLong_Check({o}))"
    if isinstance(t, NamedT):
        return f"PyObject_TypeCheck({o}, (PyTypeObject *)tt_py_record_{mangle(t)})"
    return PY_CHECKS[runtime_class(t)].format(o)


def exactly(t: Type, o: str) -> str:
    twin, kind = twin_of(t), runtime_class(t)
    if twin is not None and twin.text_class:
        path = f'tt_py_is_text_class({o}, tt_py_twin_{crossing_name(t)}, "{twin.text_class}")'
        return f"(PyUnicode_CheckExact({o}) || {path})" if isinstance(t, EitherT) else path
    if twin is not None and not twin.base:
        return f"Py_IS_TYPE({o}, (PyTypeObject *)tt_py_twin_{crossing_name(t)})"
    if isinstance(t, NamedT):
        return f"Py_IS_TYPE({o}, (PyTypeObject *)tt_py_record_{mangle(t)})"
    if twin is not None or kind == "bool" or kind not in PY_CHECKS:
        return "PyFloat_CheckExact(o)" if t == FLOAT else admits(t, o)
    return PY_CHECKS[kind].format(o).replace("_Check", "_CheckExact")


def from_either(t: OptT | UnionT) -> str:
    if isinstance(t, UnionT):
        return from_union(t)
    inner = from_python(t.inner, "&self", "o", "&v")
    return (
        f"if (o == Py_None) {{ *out = ({ctype(t)}){{0}}; return 1; }} "
        f"tt_py_at self = *at; self.or_none = true; {ctype(t.inner)} v; if (!{inner}) return 0; "
        f"*out = tt_some_{mangle(t)}(v); return 1;"
    )


def from_union(t: UnionT) -> str:
    def tried(i: int, holds: str) -> str:
        e = t.members[i]
        read = from_python(e, "at", "o", "&v")
        return (
            f"if ({holds}) {{ {ctype(e)} v; if (!{read}) return 0; *out = ({ctype(t)}){{{i}, .m{i} = v}}; return 1; }}"
        )

    order = sorted(range(len(t.members)), key=lambda i: (isinstance(t.members[i], BoxFnT), t.members[i] == FLOAT))
    exact = [tried(i, exactly(t.members[i], "o")) for i in order]
    loose = [tried(i, f"!strict && {admits(t.members[i], 'o')}") for i in order]
    wrong = f'return tt_py_wrong(at, "{outside_name(t)}", o);'
    return " ".join([*exact, "bool strict = tt_py_strict(at);", *loose, wrong])


def object_from_python(t: ClassT) -> str:
    return (
        f"tt_py_object *b = {lent(t, 'at', 'o', False)}; if (!b) return 0; "
        f"*out = tt_copy_{mangle(t)}(&{value_of(t, 'b')}); tt_py_release(b); if (!tt_unwinding) return 1; "
        f"{drop(t, 'out')} tt_py_raise(); return 0;"
    )


def function_from_python(t: FnT | BoxFnT) -> str:
    q = "" if isinstance(t, FnT) else block_type(t)
    lent = f"*out = ({local_type(t)}){{{{tt_py_call_{crossing_name(t)}}}, o}};"
    held = f"({q}){{{{tt_py_call_{crossing_name(t)}}}, 1, tt_py_free_{crossing_name(t)}, Py_NewRef(o), NULL}}"
    kept = f"{q} *b = tt_alloc(sizeof({q})); *b = {held}; *out = b;"
    wrong = f"return tt_py_wrong(at, {c_string(outside_name(t))[0]}, o);"
    return f"if (!{admits(t, 'o')}) {wrong} {kept if q else lent} return 1;"


def from_python_body(t: Type) -> str:
    twin = twin_of(t)
    if twin is not None:
        return twin_from_python(t, twin)
    if isinstance(t, ClassT):
        return object_from_python(t)
    if isinstance(t, FnT | BoxFnT):
        return function_from_python(t)
    return holder_from_python(t)


def holder_from_python(t: Type) -> str:
    if isinstance(t, OptT | UnionT):
        return from_either(t)
    if isinstance(t, DictT):
        return from_dict(t)
    if isinstance(t, SetT):
        return from_set(t)
    if isinstance(t, TupleT):
        return from_tuple(t)
    assert isinstance(t, ListT)
    m, item = mangle(t), from_python(t.elem, "&in", "w.item", "&r.data[r.len]")
    return (
        f'if (!{sequence_api(t)}_Check(o)) return tt_py_wrong(at, "{outside_name(t)}", o); '
        f"tt_py_walk w = tt_py_walk_in(at, o); {ctype(t)} r = tt_new_{m}(w.size); "
        "while (tt_py_next_item(&w)) { tt_py_at in = {.up = at, .item = r.len}; "
        f"if ({item}) r.len++; else tt_py_walk_stop(&w); }} {ended(m)}"
    )


def local_type(t: Type) -> str:
    return f"tt_py_lent_{crossing_name(t)}" if isinstance(t, FnT) else ctype(t)


def strictly(t: Type) -> str:
    if isinstance(t, OptT | UnionT | FnT | BoxFnT) or t == JSONV:
        return ""
    twin = twin_of(t)
    shown = twin_shown(t, twin) if twin else outside_name(t)
    return f'if (!{exactly(t, "o")} && tt_py_strict(at)) return tt_py_wrong(at, "{shown}", o); '


def reader_head(t: Type) -> str:
    return f"static int tt_py_into_{crossing_name(t)}(const tt_py_at *at, PyObject *o, {local_type(t)} *out)"


def converters(types: list[Type]) -> list[str]:
    given = [t for t in types if not isinstance(t, FnT)]
    defs = [
        *(f"{reader_head(t)} {{ {strictly(t)}{from_python_body(t)} }}" for t in types if not gives_future(t)),
        *(f"static PyObject *tt_py_of_{crossing_name(t)}({ctype(t)} *v) {{ {to_python_body(t)} }}" for t in given),
    ]
    return [*map(prototype, defs), *defs]
