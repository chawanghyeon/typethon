from typethon.codegen.c_definitions import prototype
from typethon.codegen.c_names import crossing_name, ctype, mangle
from typethon.codegen.callables import block_type
from typethon.codegen.enums import text_arrays
from typethon.codegen.exports import FROM_PYTHON, mirrored, twin_of
from typethon.codegen.intrinsics import c_string, constant
from typethon.codegen.values import drop, live_entry, variants
from typethon.middle.types import (
    BOOL,
    BYTES,
    FLOAT,
    INT,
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
    show,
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
    if twin.header:
        return f"return tt_py_twin_of_{mangle(t)}(v, tt_py_twin_{crossing_name(t)});"
    items = ", ".join(to_python(part, f"&v->f_{name}") for _, name, part in twin.parts)
    return f"return tt_py_twin_made(tt_py_twin_{crossing_name(t)}, (PyObject *[]){{{items}}}, {len(twin.parts)});"


def twin_from_python(t: Type, twin: PythonTwin) -> str:
    refused = f'if (!{admits(t, "o")}) return tt_py_wrong(at, "{twin.shown or twin.name}", o);'
    if twin.text_class:
        return f"{refused} return tt_py_text_of(at, o, out);"
    if twin.header:
        return f"{refused} return tt_py_twin_into_{mangle(t)}(at, o, tt_py_twin_{crossing_name(t)}, out);"
    reads = " ".join(
        f'x = PyObject_GetAttrString(o, "{attribute}"); '
        f"ok = x && {from_python(part, 'at', 'x', f'&out->f_{name}')}; Py_XDECREF(x); if (!ok) return 0;"
        for attribute, name, part in twin.parts
    )
    return f"{refused} PyObject *x; bool ok; {reads} return 1;"


def object_to_python(t: ClassT) -> str:
    return (
        f"tt_py_object *o = tt_py_alloc(tt_py_type_{mangle(t)}, sizeof(tt_py_{mangle(t)})); if (!o) return NULL; "
        f"{value_of(t, 'o')} = tt_copy_{mangle(t)}(v); "
        "if (tt_unwinding) { Py_DECREF(o); return tt_py_raise(); } return (PyObject *)o;"
    )


def to_python_body(t: Type) -> str:
    twin = twin_of(t)
    if twin is not None:
        return twin_to_python(t, twin)
    if isinstance(t, ClassT | BoxFnT):
        return "return tt_py_function((*v)->origin);" if isinstance(t, BoxFnT) else object_to_python(t)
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
    shown = c_string(show(t))[0]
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


def refined_header(types: list[Type]) -> list[str]:
    found = [r for t in types for r in refinements(t) if isinstance(r, LitT) or r.twin is None]
    names = sorted({"Literal" if isinstance(r, LitT) else "NewType" for r in found})
    made = {r.label: r.name for r in found if isinstance(r, NewT)}
    imports = [f"from typing import {', '.join(names)}"] if names else []
    return [*imports, *(f'{label} = NewType("{label}", {base})' for label, base in made.items())]


def dropped(owned: list[tuple[Type, str]]) -> str:
    return " ".join(drop(t, place) for t, place in owned if not is_copy(t) and not isinstance(t, FnT))


def from_tuple(t: TupleT) -> str:
    out = [f'if (!tt_py_tuple_of(at, "{show(t)}", o, {len(t.elems)})) return 0;']
    if isinstance(t, NamedT):
        out.insert(0, f'if (!{admits(t, "o")}) return tt_py_wrong(at, "{t.name}", o);')
    for k, e in enumerate(t.elems):
        undo = dropped([(t.elems[j], f"&out->f{j}") for j in range(k)])
        item = from_python(e, f"&in{k}", f"PyTuple_GET_ITEM(o, {k})", f"&out->f{k}")
        out.append(f"tt_py_at in{k} = {{.up = at, .item = {k}}}; if (!{item}) {{ {undo} return 0; }}")
    return " ".join([*out, "return 1;"])


def from_dict(t: DictT) -> str:
    m, undo = mangle(t), dropped([(t.key, "&key")])
    key, value = from_python(t.key, "&kat", "k", "&key"), from_python(t.value, "&vat", "x", "&val")
    twin = unlike(t.key, "&kat", "k", "equal to another key")
    return (
        f'if (!PyDict_Check(o)) return tt_py_wrong(at, "{show(t)}", o); '
        f"{ctype(t)} r = ({ctype(t)}){{0}}; Py_ssize_t pos = 0; int64_t n = 0; PyObject *k, *x; "
        f"while (PyDict_Next(o, &pos, &k, &x)) {{ {ctype(t.key)} key; {ctype(t.value)} val; "
        'tt_py_at kat = {.up = at, .step = "key", .key = k}, vat = {.up = at, .step = "value of key", .key = k}; '
        f"if (!{key}) {{ tt_drop_{m}(&r); return 0; }} "
        f"if (!{value}) {{ {undo} tt_drop_{m}(&r); return 0; }} tt_put_{m}(&r, key, val); "
        f"if (tt_unwinding) {{ tt_drop_{m}(&r); tt_py_raise(); return 0; }} "
        f"if (r.used != ++n) {{ tt_drop_{m}(&r); return {twin}; }} }} "
        "*out = r; return 1;"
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
        f"PyObject *r = {new_set(t)}, *dummy = tt_py_set_dummy(); "
        "if (!r || !dummy) { Py_XDECREF(r); return NULL; } "
        "PySetObject *so = (PySetObject *)r; so->finger = v->finger; if (!v->keys.len) return r; "
        "setentry *table = v->keys.len > PySet_MINSIZE ? PyMem_Calloc((size_t)v->keys.len, sizeof(setentry)) "
        ": so->smalltable; if (!table) { Py_DECREF(r); return PyErr_NoMemory(); } "
        "so->table = table; so->mask = v->keys.len - 1; for (int64_t j = 0; j < v->keys.len; j++) { "
        "if (v->live[j] == 2) { table[j].key = dummy; table[j].hash = -1; so->fill++; } "
        f"if (v->live[j] != 1) continue; PyObject *x = {item}; if (!x) {{ Py_DECREF(r); return NULL; }} "
        "table[j].key = x; table[j].hash = v->hashes[j]; so->fill++; so->used++; } return r;"
    )


def unlike(t: Type, at: str, o: str, why: str) -> str:
    return f'tt_py_unlike({at}, "{show(t)}", {o}, "{why}")'


def from_mirrored_set(t: SetT) -> str:
    m, item = mangle(t), from_python(t.elem, "&in", "e->key", "&r.keys.data[i]")
    return (
        f"PySetObject *so = (PySetObject *)o; {ctype(t)} r = ({ctype(t)}){{0}}; r.finger = so->finger; "
        f"if (so->fill) {{ tt_stable_{m}(&r, so->mask + 1); r.fill = so->fill; r.used = so->used; }} "
        "for (Py_ssize_t i = 0, k = 0; so->fill && i <= so->mask; i++) { setentry *e = &so->table[i]; "
        "if (!e->key) continue; if (e->hash == -1) { r.live[i] = 2; continue; } "
        f"tt_py_at in = {{.up = at, .item = k++}}; if (!{item}) {{ tt_drop_{m}(&r); return 0; }} "
        "r.hashes[i] = e->hash; r.live[i] = 1; "
        f"if (tt_shash_{m}(&r.keys.data[i]) != e->hash) {{ tt_drop_{m}(&r); "
        f"return {unlike(t.elem, '&in', 'e->key', 'with its own __hash__')}; }} }} *out = r; return 1;"
    )


def from_set(t: SetT) -> str:
    m, item = mangle(t), from_python(t.elem, "&in", "x", "&v")
    check = PY_CHECKS[runtime_class(t)].format("o")
    wrong = f'if (!{check}) return tt_py_wrong(at, "{show(t)}", o); '
    if mirrored(t.elem):
        return wrong + from_mirrored_set(t)
    return (
        wrong + f"{ctype(t)} r = ({ctype(t)}){{0}}; PyObject *it = PyObject_GetIter(o), *x; if (!it) return 0; "
        f"for (Py_ssize_t i = 0; (x = PyIter_Next(it)); i++) {{ {ctype(t.elem)} v; "
        f"tt_py_at in = {{.up = at, .item = i}}; int ok = {item}; if (ok) tt_add_{m}(&r, v); "
        f"if (ok && r.used != i + 1) ok = {unlike(t.elem, '&in', 'x', 'equal to another item')}; Py_DECREF(x); "
        f"if (!ok) {{ Py_DECREF(it); tt_drop_{m}(&r); return 0; }} }} "
        f"Py_DECREF(it); if (PyErr_Occurred()) {{ tt_drop_{m}(&r); return 0; }} *out = r; return 1;"
    )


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
    order = sorted(range(len(t.members)), key=lambda i: (isinstance(t.members[i], BoxFnT), t.members[i] != BOOL))
    tries = " ".join(
        f"if ({admits(e, 'o')}) {{ {ctype(e)} v; if (!{from_python(e, 'at', 'o', '&v')}) return 0; "
        f"*out = ({ctype(t)}){{{i}, .m{i} = v}}; return 1; }}"
        for i, e in ((i, t.members[i]) for i in order)
    )
    return f'{tries} return tt_py_wrong(at, "{show(t)}", o);'


def object_from_python(t: ClassT) -> str:
    return (
        f"tt_py_object *b = {lent(t, 'at', 'o', False)}; if (!b) return 0; "
        f"*out = tt_copy_{mangle(t)}(&{value_of(t, 'b')}); tt_py_release(b); if (!tt_unwinding) return 1; "
        f"{drop(t, 'out')} tt_py_raise(); return 0;"
    )


def function_from_python(t: FnT | BoxFnT) -> str:
    m, q = mangle(t), "" if isinstance(t, FnT) else block_type(t)
    lent = f"*out = ({local_type(t)}){{{{tt_py_call_{m}}}, o}};"
    held = f"({q}){{{{tt_py_call_{m}}}, 1, tt_py_free_{m}, Py_NewRef(o)}}"
    kept = f"{q} *b = tt_alloc(sizeof({q})); *b = {held}; *out = b;"
    wrong = f"return tt_py_wrong(at, {c_string(show(t))[0]}, o);"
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
    api = sequence_api(t)
    m, item = mangle(t), from_python(t.elem, "&in", f"{api}_GET_ITEM(o, i)", "&r.data[i]")
    return (
        f'if (!{api}_Check(o)) return tt_py_wrong(at, "{show(t)}", o); '
        f"Py_ssize_t n = {api}_GET_SIZE(o); {ctype(t)} r = tt_new_{m}(n); "
        f"for (Py_ssize_t i = 0; i < n; i++) {{ tt_py_at in = {{.up = at, .item = i}}; "
        f"if (!{item}) {{ r.len = i; tt_drop_{m}(&r); return 0; }} }} r.len = n; *out = r; return 1;"
    )


def local_type(t: Type) -> str:
    return f"tt_py_lent_{mangle(t)}" if isinstance(t, FnT) else ctype(t)


def reader_head(t: Type) -> str:
    return f"static int tt_py_into_{crossing_name(t)}(const tt_py_at *at, PyObject *o, {local_type(t)} *out)"


def converters(types: list[Type]) -> list[str]:
    given = [t for t in types if not isinstance(t, FnT)]
    defs = [
        *(f"{reader_head(t)} {{ {from_python_body(t)} }}" for t in types),
        *(f"static PyObject *tt_py_of_{crossing_name(t)}({ctype(t)} *v) {{ {to_python_body(t)} }}" for t in given),
    ]
    return [*map(prototype, defs), *defs]
