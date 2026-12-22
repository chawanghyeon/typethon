import ast
from collections.abc import Callable

from typethon.astutil import is_none, tree_text
from typethon.c_types import c_function, ctype, drop, live_entry, mangle, prototype, variants
from typethon.codes import Code
from typethon.emit_c import generate
from typethon.enums import text_arrays
from typethon.errors import CompileError, error_at, help_only
from typethon.headers import EXTENSION, header
from typethon.intrinsics import c_string, constant, number_constant
from typethon.mir import Body
from typethon.program import (
    INIT,
    Class,
    Func,
    Param,
    ParamKind,
    Program,
    field_params,
    positional_params,
    public,
    shown_params,
)
from typethon.special import SPECIAL
from typethon.types import (
    BOOL,
    BYTES,
    EXCEPTION,
    FLOAT,
    INT,
    LIBRARY,
    NONE,
    STR,
    BoxFnT,
    ClassT,
    DictT,
    DynT,
    EnumT,
    FnT,
    FrozenSetT,
    ListT,
    LitT,
    Mode,
    NamedT,
    NewT,
    OptT,
    SetT,
    TupleT,
    Type,
    UnionT,
    VarTupleT,
    components,
    is_copy,
    made_of,
    refinements,
    runtime_class,
    show,
    temporal,
)

PRELUDE = "#define PY_SSIZE_T_CLEAN\n#include <Python.h>\n#define TT_MODULE\n"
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
FROM_PYTHON: dict[Type, str] = {
    INT: "tt_py_int",
    FLOAT: "tt_py_float",
    BOOL: "tt_py_bool",
    STR: "tt_py_str",
    BYTES: "tt_py_bytes",
}
TO_PYTHON: dict[Type, str] = {
    INT: "PyLong_FromLongLong(*{v})",
    FLOAT: "PyFloat_FromDouble(*{v})",
    BOOL: "PyBool_FromLong(*{v})",
    STR: "PyUnicode_DecodeUTF8(({v})->ptr, ({v})->len, NULL)",
    BYTES: "PyBytes_FromStringAndSize(({v})->ptr, ({v})->len)",
}
MIRRORED = (INT, BOOL)


def mirrored(t: Type) -> bool:
    return made_of(t, MIRRORED, TupleT)


REACHED = "a function or class Python reaches cannot take, return or hold"
TAKEN = "only a class instance passes as inout, as Python sees it change, for now"


def exported(prog: Program) -> list[Func]:
    if prog.exports is not None:
        return [prog.funcs[name] for name in prog.exports if name in prog.funcs]
    return [f for f in prog.funcs.values() if f.owner is None and public(f.name)]


def exported_names(prog: Program, names: list[str]) -> list[str]:
    if prog.exports is not None:
        return [name for name in prog.exports if name in names]
    return [name for name in names if public(name)]


def check_signature(func: Func) -> None:
    for p in func.params:
        if p.kind is ParamKind.KWARGS:
            raise error_at(
                func.node,
                Code.INVALID_EXPORT,
                f"`{func.name}` cannot be called from Python: `**{p.name}` is not bound by the module yet",
            )
        if p.only and not (func.receiver and p is func.params[0]):
            raise error_at(
                func.node,
                Code.INVALID_EXPORT,
                f"`{func.name}` cannot be called from Python: `{p.name}` is positional-only, "
                "and the module binds each argument by name as well",
            )
        if p.mode == Mode.INOUT and not isinstance(p.type, ClassT):
            what = f"inout {show(p.type)}"
            raise error_at(
                func.node,
                Code.INVALID_EXPORT,
                f"`{func.name}` cannot be called from Python: `{p.name}` is {what}; {TAKEN}",
            )


def check_special(prog: Program, t: ClassT) -> None:
    found = [f for f in prog.funcs.values() if f.owner == t.name and f.name.rpartition(".")[2] in SPECIAL]
    if found:
        raise error_at(
            found[0].node,
            Code.INVALID_EXPORT,
            f"`{t.name}` crosses into Python, and Python would not call its special method `{found[0].node.name}`",
            help_only("keep the class inside the module, or write the method under a name Python calls"),
        )


def lends(p: Param, ref: bool) -> bool:
    return ref and isinstance(p.type, ClassT)


def value_of(t: ClassT, obj: str) -> str:
    return f"((tt_py_{mangle(t)} *){obj})->v"


def to_python(t: Type, v: str) -> str:
    if t in TO_PYTHON:
        return TO_PYTHON[t].format(v=v)
    return f"tt_py_of_{mangle(t)}({v})"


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


def to_python_body(t: Type) -> str:
    if isinstance(t, ClassT):
        return (
            f"tt_py_object *o = tt_py_alloc(tt_py_type_{mangle(t)}, sizeof(tt_py_{mangle(t)})); if (!o) return NULL; "
            f"{value_of(t, 'o')} = tt_copy_{mangle(t)}(v); return (PyObject *)o;"
        )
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
    return f"{FROM_PYTHON.get(t) or 'tt_py_into_' + mangle(t)}({at}, {o}, {out})"


def field_types(prog: Program, classes: list[ClassT]) -> list[Type]:
    return [ft for t in classes for ft in prog.classes[t.name].fields.values()]


def refined_header(types: list[Type]) -> list[str]:
    found = [r for t in types for r in refinements(t)]
    names = sorted({"Literal" if isinstance(r, LitT) else "NewType" for r in found})
    made = {r.label: r.name for r in found if isinstance(r, NewT)}
    imports = [f"from typing import {', '.join(names)}"] if names else []
    return [*imports, *(f'{label} = NewType("{label}", {base})' for label, base in made.items())]


def dropped(owned: list[tuple[Type, str]]) -> str:
    return " ".join(drop(t, place) for t, place in owned if not is_copy(t))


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
    order = sorted(range(len(t.members)), key=lambda i: t.members[i] != BOOL)
    tries = " ".join(
        f"if ({admits(e, 'o')}) {{ {ctype(e)} v; if (!{from_python(e, 'at', 'o', '&v')}) return 0; "
        f"*out = ({ctype(t)}){{{i}, .m{i} = v}}; return 1; }}"
        for i, e in ((i, t.members[i]) for i in order)
    )
    return f'{tries} return tt_py_wrong(at, "{show(t)}", o);'


def from_python_body(t: Type) -> str:
    if isinstance(t, ClassT):
        return (
            f"tt_py_object *b = {lent(t, 'at', 'o', False)}; if (!b) return 0; "
            f"*out = tt_copy_{mangle(t)}(&{value_of(t, 'b')}); tt_py_release(b); return 1;"
        )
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


def methods(prog: Program, t: ClassT) -> list[Func]:
    return [f for f in prog.funcs.values() if f.owner == t.name and public(f.name)]


def constant_default(e: ast.expr) -> bool:
    return isinstance(e, ast.Constant) or (isinstance(e, ast.Tuple) and all(map(constant_default, e.elts)))


def holds_temporal(t: Type) -> bool:
    return temporal(t) or any(holds_temporal(c) for c in components(t))


def temporal_error(node: ast.AST, what: str) -> CompileError:
    return error_at(
        node,
        Code.INVALID_EXPORT,
        f"{what} holds a date or time, and Python cannot take or return one in an extension module yet",
        help_only("pass an ISO 8601 `str` across, and read it with `fromisoformat` inside"),
    )


def reject_temporal_fields(prog: Program, t: ClassT) -> None:
    if any(holds_temporal(ft) for ft in prog.classes[t.name].fields.values()):
        raise temporal_error(prog.classes[t.name].node, f"`{t.name}`")


def signature_types(funcs: list[Func]) -> list[Type]:
    for f in funcs:
        if any(holds_temporal(t) for t in [*(p.type for p in f.params), f.ret]):
            raise temporal_error(f.node, f"`{f.name}`")
        lent = next((p.name for p in f.params if isinstance(p.type, FnT | BoxFnT)), None)
        if lent is not None:
            raise error_at(
                f.node,
                Code.INVALID_EXPORT,
                f"`{f.name}` takes the function `{lent}`, and Python cannot pass one into an extension module yet",
                KEPT_INSIDE,
            )
        built = next((p.name for p in f.params if p.default is not None and not constant_default(p.default)), None)
        if built is not None:
            raise error_at(
                f.node,
                Code.INVALID_EXPORT,
                f"`{f.name}` builds the default of `{built}` at each call, and Python cannot call one that does yet",
                help_only("give it a constant default, or leave it out of `__all__`"),
            )
        if f.generator or f.coroutine:
            kind = "a generator" if f.generator else "a coroutine"
            raise error_at(
                f.node,
                Code.INVALID_EXPORT,
                f"`{f.name}` is {kind}, and Python cannot call one in an extension module yet",
                help_only("give Python a plain function that returns the result, or leave this one out of `__all__`"),
            )
    return [*(p.type for f in funcs for p in f.params), *(f.ret for f in funcs if f.ret != NONE)]


def initializer(prog: Program, t: ClassT) -> Func | None:
    return prog.funcs.get(f"{t.name}.__init__")


def constructed_by(prog: Program, t: ClassT) -> list[Func]:
    init = initializer(prog, t)
    return [*methods(prog, t), *([init] if init else [])]


def check_library(t: Type, node: ast.AST) -> None:
    if t in LIBRARY:
        raise error_at(
            node,
            Code.INVALID_EXPORT,
            f"`{show(t)}` is a type from the standard library, and {REACHED} one yet",
            help_only(f"pass its text as a `str` across, and build the {show(t)} with `{show(t)}(text)` inside"),
        )


def crossing_roots(prog: Program, funcs: list[Func]) -> list[tuple[Type, ast.AST]]:
    return [
        *((t, funcs[0].node) for t in signature_types(funcs)),
        *((ClassT(name), prog.classes[name].node) for name in exported_names(prog, prog.class_order)),
    ]


KEPT_INSIDE = help_only("call it from a function of the module, or leave it out of `__all__`")


def reject_exception_value(t: Type, node: ast.AST) -> None:
    if t == EXCEPTION:
        raise error_at(
            node,
            Code.INVALID_EXPORT,
            f"an exception is a value only inside the module, and {REACHED} one yet",
            help_only("raise it, or pass its `str(e)` across"),
        )


def reject_dataclass_options(prog: Program, t: Type) -> None:
    if not isinstance(t, ClassT):
        return
    cls = prog.classes[t.name]
    if cls.dataclass and (not cls.eq or cls.uncompared or cls.unshown):
        raise error_at(
            cls.node,
            Code.INVALID_EXPORT,
            f"`{t.name}` leaves out `eq`, `compare=False` or `repr=False`, and {REACHED} one yet",
            help_only("export a dataclass that compares and shows every field"),
        )


def reject_function_value(t: Type, node: ast.AST) -> None:
    if isinstance(t, FnT | BoxFnT):
        raise error_at(
            node,
            Code.INVALID_EXPORT,
            f"{show(t)} is a function value, and {REACHED} one yet",
            KEPT_INSIDE,
        )


def crossing(prog: Program, funcs: list[Func]) -> list[Type]:
    seen: list[Type] = []
    entered: set[Type] = set()

    def visit(t: Type, node: ast.AST) -> None:
        check_library(t, node)
        reject_function_value(t, node)
        reject_exception_value(t, node)
        reject_dataclass_options(prog, t)
        if t in entered:
            return
        if isinstance(t, DynT) or (isinstance(t, ClassT) and "[" in t.name):
            held = "has subclasses" if isinstance(t, DynT) else "is a copy of a generic class"
            what = "an object that may be any of them" if isinstance(t, DynT) else "one"
            raise error_at(
                prog.classes[t.name].node,
                Code.INVALID_EXPORT,
                f"`{t.name}` {held}, and {REACHED} {what} yet",
                help_only("list in `__all__` only the functions and classes that do not"),
            )
        if isinstance(t, EnumT):
            raise error_at(
                prog.enums[t.name].node,
                Code.INVALID_EXPORT,
                f"`{t.name}` is an enum, and {REACHED} one yet",
                help_only("pass its `value` across, and build the member with `" + t.name + "(value)` inside"),
            )
        entered.add(t)
        parts = components(t)
        if isinstance(t, ClassT) and prog.classes[t.name].abstract:
            raise error_at(
                prog.classes[t.name].node,
                Code.INVALID_EXPORT,
                f"`{t.name}` is abstract, and Python could build one",
                help_only("list in `__all__` only the classes that implement every abstract method"),
            )
        if isinstance(t, ClassT):
            reject_temporal_fields(prog, t)
            parts = [*prog.classes[t.name].fields.values(), *signature_types(constructed_by(prog, t))]
        for part in parts:
            visit(part, node)
        if t not in FROM_PYTHON:
            seen.append(t)

    for t, node in crossing_roots(prog, funcs):
        visit(t, node)
    return seen


def converters(types: list[Type]) -> list[str]:
    defs = [
        *(
            f"static int tt_py_into_{mangle(t)}(const tt_py_at *at, PyObject *o, {ctype(t)} *out) {{ "
            f"{from_python_body(t)} }}"
            for t in types
        ),
        *(f"static PyObject *tt_py_of_{mangle(t)}({ctype(t)} *v) {{ {to_python_body(t)} }}" for t in types),
    ]
    return [*map(prototype, defs), *defs]


def default_value(t: Type, value: ast.expr) -> str:
    if isinstance(t, OptT):
        empty = is_none(value)
        return f"({ctype(t)}){{0}}" if empty else f"tt_some_{mangle(t)}({default_value(t.inner, value)})"
    if isinstance(t, TupleT):
        assert isinstance(value, ast.Tuple)
        items = ", ".join(default_value(e, v) for e, v in zip(t.elems, value.elts, strict=True))
        return f"({ctype(t)}){{{items}}}"
    assert isinstance(value, ast.Constant)
    v = value.value
    return number_constant(t, v)


def conversion(label: str, p: Param, k: int, ref: bool, fail: str) -> list[str]:
    local = f"_{k + 1}"
    at = f'const tt_py_at at{k} = {{.fn = "{label}", .name = "{p.name}"}};'
    if lends(p, ref):
        assert isinstance(p.type, ClassT)
        borrow = lent(p.type, f"&at{k}", f"given[{k}]", p.mode == Mode.INOUT)
        return [
            at,
            f"tt_py_object *b{k} = {borrow};",
            f"if (!b{k}) {{ {fail} }}",
            f"{ctype(p.type)} *{local} = &{value_of(p.type, f'b{k}')};",
        ]
    convert = f"if (!{from_python(p.type, f'&at{k}', f'given[{k}]', '&' + local)}) {{ {fail} }}"
    if p.default is None:
        return [f"{ctype(p.type)} {local};", at, convert]
    return [
        f"{ctype(p.type)} {local};",
        at,
        f"if (given[{k}]) {{ {convert} }} else {local} = {default_value(p.type, p.default)};",
    ]


def arguments(label: str, params: list[Param], refs: list[bool]) -> tuple[list[str], list[str]]:
    lines: list[str] = []
    undo: list[str] = []
    packed = next((k for k, p in enumerate(params) if p.kind is ParamKind.PACKED), None)
    for k, (p, ref) in enumerate(zip(params, refs, strict=True)):
        held = [f"Py_CLEAR(given[{packed}]);"] if packed is not None and k <= packed else []
        lines += conversion(label, p, k, ref, " ".join([*held, *undo, "return NULL;"]))
        lines += [f"Py_CLEAR(given[{k}]);"] if k == packed else []
        undo.append(f"tt_py_release(b{k});" if lends(p, ref) else dropped([(p.type, f"&_{k + 1}")]))
    return lines, undo


PARAM_LETTERS = {ParamKind.POSITIONAL: "p", ParamKind.PACKED: "*", ParamKind.KEYWORD: "k"}


def binding(label: str, named: list[Param], self: int, slots: int) -> list[str]:
    names = ", ".join(f'"{p.name}"' for p in named) or "NULL"
    positional = positional_params(named)
    required = sum(p.default is None for p in positional)
    kinds = "".join(PARAM_LETTERS[p.kind].upper() if p.default is None else PARAM_LETTERS[p.kind] for p in named)
    return [
        f"static const char *const names[] = {{{names}}};",
        f'static const tt_py_sig sig = {{"{label}", names, {len(named)}, {required}, {self}, '
        f'{len(positional)}, "{kinds}"}};',
        f"PyObject *given[{max(slots, 1)}];",
    ]


def python_name(func: Func) -> str:
    return f"tt_py_{c_function(func.name)}"


def getter(func: Func) -> str:
    return f"tt_py_prop_{c_function(func.name)}"


def default_text(e: ast.expr) -> str:
    text = tree_text(e)
    try:
        ast.literal_eval(text)
    except ValueError:
        return "..."
    return text


def text_signature(name: str, bound: list[str], params: list[Param]) -> str:
    shown = shown_params(params, lambda p: p.name if p.default is None else f"{p.name}={default_text(p.default)}")
    return c_string(f"{name}({', '.join([*bound, *shown])})\n--\n\n")[0]


def method_row(func: Func) -> str:
    name = func.name.rpartition(".")[2]
    bound = ["$self" if func.receiver else "$module", "/"]
    params = func.params[int(func.receiver) :]
    function = f"(PyCFunction)(void (*)(void)){python_name(func)}"
    flags = "METH_FASTCALL | METH_KEYWORDS" + (" | METH_STATIC" if func.decorator == "staticmethod" else "")
    return f'{{"{name}", {function}, {flags}, {text_signature(name, bound, params)}}},'


BIND_DICT = "if (!tt_py_bind_dict(&sig, args, kw, given)) return NULL;"


def wrapper(func: Func, body: Body, new: ClassT | None = None) -> str:
    n, self = len(func.params), int(func.receiver)
    head = f"static PyObject *{python_name(func)}(PyObject *self, PyObject *const *args, Py_ssize_t nargs, "
    head += "PyObject *kw) {"
    bind = f"if (!tt_py_bind(&sig, args, nargs, kw, given + {self})) return NULL;"
    if new is not None:
        head = f"static PyObject *tt_py_new_{mangle(new)}(PyTypeObject *type, PyObject *args, PyObject *kw) {{"
        bind = BIND_DICT
    lines = [
        head,
        *binding(func.name, func.params[self:], self, n),
        "given[0] = self;" if self else "",
        bind,
        "tt_find_stack_floor();",
    ]
    refs = [body.locals[i].ref is not None for i in range(1, n + 1)]
    converted, undo = arguments(func.name, func.params, refs)
    lines += converted
    args = ", ".join(
        f"&_{k + 1}" if ref and not lends(p, ref) else f"_{k + 1}"
        for k, (p, ref) in enumerate(zip(func.params, refs, strict=True))
    )
    call = f"{c_function(func.name)}({args});"
    lines.append(call if func.ret == NONE else f"{ctype(func.ret)} r = {call}")
    lines += [u for u, p in zip(undo, func.params, strict=True) if p.mode != Mode.OWN]
    lines.append("if (tt_unwinding) return tt_py_raise();")
    if func.ret == NONE:
        lines.append("Py_RETURN_NONE;")
        return "\n    ".join(lines) + "\n}"
    lines.append(f"PyObject *o = {to_python(func.ret, '&r')};")
    lines.append(dropped([(func.ret, "&r")]))
    lines.append("return o;")
    return "\n    ".join(lines) + "\n}"


def exception_types(name: str, prog: Program) -> str:
    bases, public = prog.exceptions, exported_names(prog, list(prog.exceptions))
    order = list(bases)
    return "".join(
        f' || !(tt_py_exceptions[{k}] = tt_py_add_exception(m, "{name}.{e}", '
        f"{f'tt_py_exceptions[{order.index(b)}]' if b in bases else f'PyExc_{b}'}, {int(e in public)}))"
        for k, (e, b) in enumerate(bases.items())
    )


def field_default(cls: Class, name: str, value: Callable[[ast.expr], str]) -> str:
    parts: list[str] = []
    if name in cls.defaults:
        parts.append(f"default={value(cls.defaults[name])}")
    if name in cls.factories:
        parts.append(f"default_factory=lambda: {value(cls.factories[name])}")
    if name in cls.keyword_only:
        parts.append("kw_only=True")
    if len(parts) == 1 and name in cls.defaults:
        return f" = {value(cls.defaults[name])}"
    return f" = field({', '.join(parts)})" if parts else ""


def dataclass_decorator(cls: Class) -> str:
    return "@dataclass(frozen=True)" if cls.frozen else "@dataclass"


def dataclass_import(prog: Program, classes: list[ClassT]) -> list[str]:
    described = [prog.classes[t.name] for t in classes if prog.classes[t.name].dataclass]
    uses_field = any(cls.factories or cls.keyword_only for cls in described)
    imported = "dataclass, field" if uses_field else "dataclass"
    return [f"from dataclasses import {imported}"] if described else []


def dataclass_source(prog: Program, t: ClassT, value: Callable[[ast.expr], str], calls: list[str]) -> str:
    cls = prog.classes[t.name]
    fields = [f"    {n}: {show(ft)}{field_default(cls, n, value)}" for n, ft in cls.fields.items()]
    body = [*fields, *([""] if fields and calls else []), *calls] or ["    pass"]
    return "\n".join([*([dataclass_decorator(cls)] if cls.dataclass else []), f"class {t.name}:", *body])


def record_sources(prog: Program, value: Callable[[ast.expr], str]) -> list[str]:
    def field_line(name: str, t: Type, default: ast.expr | None) -> str:
        return f"    {name}: {show(t)}{'' if default is None else f' = {value(default)}'}"

    return [
        "\n".join([f"class {name}(NamedTuple):", *map(field_line, t.names, t.elems, defaults)])
        for name, (t, defaults) in prog.records.items()
    ]


def records_made(prog: Program) -> str:
    if not prog.records:
        return ""
    source = "\n".join(
        ["from __future__ import annotations", "from typing import NamedTuple", *record_sources(prog, tree_text)]
    )
    names = ", ".join(f'"{name}"' for name in prog.records)
    slots = ", ".join(f"&tt_py_record_{mangle(t)}" for t, _ in prog.records.values())
    public = set(exported_names(prog, list(prog.records)))
    flags = ", ".join(str(int(name in public)) for name in prog.records)
    return (
        f" || !tt_py_records(m, {c_string(source)[0]}, (const char *[]){{{names}}}, (PyObject **[]){{{slots}}}, "
        f"(const int[]){{{flags}}}, {len(prog.records)})"
    )


def described(prog: Program, classes: list[ClassT]) -> str:
    if not classes:
        return ""
    head = ["from __future__ import annotations"] if prog.postponed else []
    classes = [t for t in classes if prog.classes[t.name].dataclass]
    if not classes:
        return ""
    lines = [
        *head,
        "global dataclass, field",
        *dataclass_import(prog, classes),
        *refined_header(field_types(prog, classes)),
        *(dataclass_source(prog, t, tree_text, []) for t in classes),
    ]
    types = ", ".join(f"tt_py_type_{mangle(t)}" for t in classes)
    return f" || !tt_py_describe(m, {c_string(chr(10).join(lines))[0]}, (PyTypeObject *[]){{{types}}}, {len(classes)})"


def module_values_built(prog: Program) -> list[str]:
    if INIT not in prog.funcs:
        return []
    return [f"{c_function(INIT)}();", "if (tt_unwinding) { Py_DECREF(m); return tt_py_raise(); }"]


def module_init(name: str, prog: Program, funcs: list[Func], classes: list[ClassT]) -> str:
    rows = [method_row(f) for f in funcs]
    public = exported_names(prog, prog.class_order)
    types = (
        "".join(
            f" || !(tt_py_type_{mangle(t)} = tt_py_add_type(m, &tt_py_spec_{mangle(t)}, {int(t.name in public)}))"
            for t in classes
        )
        + described(prog, classes)
        + records_made(prog)
    )
    return "\n".join(
        [
            "static PyMethodDef tt_py_methods[] = {",
            *rows,
            "{NULL, NULL, 0, NULL}};",
            "static struct PyModuleDef tt_py_module = {",
            f'PyModuleDef_HEAD_INIT, .m_name = "{name}", .m_size = -1, .m_methods = tt_py_methods}};',
            f"static PyObject *tt_py_exceptions[{max(len(prog.exceptions), 1)}];",
            f"PyMODINIT_FUNC PyInit_{name.rpartition('.')[2]}(void) {{",
            "tt_out_sink = tt_py_write;",
            "tt_py_user_errors = tt_py_exceptions;",
            "PyObject *m = PyModule_Create(&tt_py_module);",
            f"if (!m{types}{exception_types(name, prog)}) {{ Py_XDECREF(m); return NULL; }}",
            *module_values_built(prog),
            "return m; }",
        ]
    )


def object_struct(t: ClassT) -> list[str]:
    m = mangle(t)
    return [
        f"typedef struct {{ tt_py_object head; {ctype(t)} v; }} tt_py_{m};",
        f"static PyTypeObject *tt_py_type_{m};",
    ]


def constructor(prog: Program, t: ClassT, head: str) -> str:
    m, cls = mangle(t), prog.classes[t.name]
    params = field_params(cls)
    label = f"{t.name}.__init__"
    converted, undo = arguments(label, params, [False] * len(params))
    fields = ", ".join(f"_{k + 1}" for k in range(len(params))) or "0"
    return (
        "\n    ".join(
            [
                head,
                *binding(label, params, 1, len(params)),
                BIND_DICT,
                *converted,
                f"tt_py_object *o = tt_py_alloc(type, sizeof(tt_py_{m}));",
                f"if (!o) {{ {' '.join(undo)} return NULL; }}",
                f"{value_of(t, 'o')} = ({ctype(t)}){{{fields}}};",
                "return (PyObject *)o;",
            ]
        )
        + "\n}"
    )


def accessors(t: ClassT, name: str, ft: Type, frozen: bool) -> list[str]:
    m, field = mangle(t), f"{value_of(t, 'self')}.f_{name}"
    getter = (
        f"static PyObject *tt_py_get_{m}_{name}(PyObject *self, void *c) {{ tt_py_object *b = (tt_py_object *)self; "
        f"if (!tt_py_borrow(b, false)) return NULL; PyObject *r = {to_python(ft, '&' + field)}; "
        "tt_py_release(b); return r; }"
    )
    if frozen:
        return [getter]
    return [
        getter,
        f"static int tt_py_set_{m}_{name}(PyObject *self, PyObject *value, void *c) {{ "
        f'tt_py_object *b = (tt_py_object *)self; const tt_py_at at = {{.name = "{t.name}.{name}"}}; {ctype(ft)} v; '
        "if (!tt_py_undeletable(value) || !tt_py_borrow(b, true)) return -1; "
        f"if (!{from_python(ft, '&at', 'value', '&v')}) {{ tt_py_release(b); return -1; }} "
        f"{dropped([(ft, '&' + field)])} {field} = v; tt_py_release(b); return 0; }}",
    ]


def constructors(prog: Program, t: ClassT, bodies: dict[str, Body]) -> list[str]:
    m, init = mangle(t), initializer(prog, t)
    params = "PyObject *args, PyObject *kw"
    if init is None:
        return [constructor(prog, t, f"static PyObject *tt_py_new_{m}(PyTypeObject *type, {params}) {{")]
    restore = (
        f"static PyObject *tt_py_restore_{m}(PyObject *cls, {params}) {{ PyTypeObject *type = (PyTypeObject *)cls;"
    )
    return [wrapper(init, bodies[init.name], t), constructor(prog, t, restore)]


def shown_and_compared(t: ClassT) -> list[str]:
    m, value = mangle(t), value_of(t, "self")
    return [
        f"static void tt_py_show_{m}(PyObject *self) {{ tt_repr_{m}(&{value}); }}",
        f"static PyObject *tt_py_repr_{m}(PyObject *self) {{ return tt_py_render(self, tt_py_show_{m}); }}",
        f"static PyObject *tt_py_compare_{m}(PyObject *self, PyObject *other, int op) {{ "
        "int c = tt_py_compared(self, other, op); if (c <= 0) return c < 0 ? NULL : Py_NewRef(Py_NotImplemented); "
        f"return tt_py_equal(self, other, op, tt_eq_{m}(&{value}, &{value_of(t, 'other')})); }}",
    ]


def field_row(m: str, name: str, frozen: bool) -> str:
    setter = "NULL" if frozen else f"tt_py_set_{m}_{name}"
    return f'{{"{name}", tt_py_get_{m}_{name}, {setter}, NULL, NULL}},'


def hashed(prog: Program, t: ClassT) -> list[str]:
    cls = prog.classes[t.name]
    if not (cls.frozen and cls.dataclass):
        return []
    m, value, fields = mangle(t), value_of(t, "self"), cls.fields
    items = " ".join(
        f"if (ok) {{ PyObject *v = {to_python(ft, f'&{value}.f_{name}')}; ok = v != NULL; "
        f"if (ok) PyTuple_SET_ITEM(items, {k}, v); }}"
        for k, (name, ft) in enumerate(fields.items())
    )
    return [
        f"static Py_hash_t tt_py_hash_{m}(PyObject *self) {{ tt_py_object *b = (tt_py_object *)self; "
        f"if (!tt_py_borrow(b, false)) return -1; PyObject *items = PyTuple_New({len(fields)}); Py_hash_t h = -1; "
        f"if (items) {{ bool ok = true; {items} if (ok) h = PyObject_Hash(items); Py_DECREF(items); }} "
        "tt_py_release(b); return h; }"
    ]


def class_slots(prog: Program, t: ClassT) -> dict[str, str]:
    m, cls, init = mangle(t), prog.classes[t.name], initializer(prog, t)
    params = init.params if init else field_params(cls)
    slots = {"new": f"tt_py_new_{m}", "dealloc": f"tt_py_dealloc_{m}"}
    if cls.dataclass:
        hash_slot = f"tt_py_hash_{m}" if cls.frozen else "PyObject_HashNotImplemented"
        slots |= {"repr": f"tt_py_repr_{m}", "richcompare": f"tt_py_compare_{m}", "hash": hash_slot}
    return slots | {
        "doc": text_signature(t.name, [], params),
        "getset": f"tt_py_fields_{m}",
        "methods": f"tt_py_methods_{m}",
    }


def python_class(prog: Program, t: ClassT, bodies: dict[str, Body]) -> str:
    m, fields = mangle(t), prog.classes[t.name].fields
    props = [f for f in methods(prog, t) if f.decorator == "property"]
    frozen = prog.classes[t.name].frozen
    rows = [field_row(m, n, frozen) for n in fields]
    rows += [f'{{"{f.name.rpartition(".")[2]}", {getter(f)}, NULL, NULL, NULL}},' for f in props]
    rows_methods = [method_row(f) for f in methods(prog, t) if f not in props]
    if initializer(prog, t) is None:
        rows_methods.append('{"__reduce__", tt_py_reduce, METH_NOARGS, NULL},')
    else:
        rows_methods.append('{"__reduce__", tt_py_reduce_restored, METH_NOARGS, NULL},')
        rows_methods.append(
            f'{{"_typethon_restore", (PyCFunction)(void (*)(void))tt_py_restore_{m}, '
            "METH_VARARGS | METH_KEYWORDS | METH_CLASS, NULL},"
        )
    slots = class_slots(prog, t)
    value = value_of(t, "self")
    return "\n".join(
        [
            *constructors(prog, t, bodies),
            *(line for name, ft in fields.items() for line in accessors(t, name, ft, frozen)),
            *(
                f"static PyObject *{getter(f)}(PyObject *self, void *c) {{ "
                f"return {python_name(f)}(self, NULL, 0, NULL); }}"
                for f in props
            ),
            f"static PyMethodDef tt_py_methods_{m}[] = {{{' '.join(rows_methods)} {{NULL, NULL, 0, NULL}}}};",
            f"static PyGetSetDef tt_py_fields_{m}[] = {{{' '.join(rows)} {{NULL, NULL, NULL, NULL, NULL}}}};",
            f"static void tt_py_dealloc_{m}(PyObject *self) {{ {drop(t, '&' + value)} tt_py_free(self); }}",
            *(shown_and_compared(t) if prog.classes[t.name].dataclass else []),
            *hashed(prog, t),
            f"static PyType_Slot tt_py_slots_{m}[] = {{"
            + " ".join(f"{{Py_tp_{slot}, (void *){f}}}," for slot, f in slots.items())
            + " {0, NULL}};",
            f'static PyType_Spec tt_py_spec_{m} = {{"{t.name}", sizeof(tt_py_{m}), 0, Py_TPFLAGS_DEFAULT, '
            f"tt_py_slots_{m}}};",
        ]
    )


def extension_source(prog: Program, bodies: list[Body], name: str) -> str:
    funcs = exported(prog)
    by_name = {body.name: body for body in bodies}
    types = crossing(prog, funcs)
    classes = [t for t in types if isinstance(t, ClassT)]
    callable_funcs = [*funcs, *(f for t in classes for f in methods(prog, t))]
    for func in callable_funcs:
        check_signature(func)
    for t in classes:
        check_special(prog, t)
    glue = [header(EXTENSION)]
    glue += [line for t in classes for line in object_struct(t)]
    glue += [f"static PyObject *tt_py_record_{mangle(t)};" for t, _ in prog.records.values()]
    glue += converters(types)
    glue += [wrapper(f, by_name[f.name]) for f in callable_funcs]
    glue += [python_class(prog, t, by_name) for t in classes]
    glue.append(module_init(name, prog, funcs, classes))
    return PRELUDE + generate(prog, bodies, glue)
