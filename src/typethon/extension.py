import ast
from importlib.resources import files

from typethon.c_types import ctype, drop, mangle
from typethon.emit_c import c_function, constant, generate
from typethon.errors import error_at
from typethon.mir import Body
from typethon.program import Func, Program
from typethon.types import (
    BOOL,
    FLOAT,
    INT,
    NONE,
    SCALARS,
    STR,
    DictT,
    ListT,
    Mode,
    OptT,
    TupleT,
    Type,
    components,
    is_copy,
    made_of,
    show,
)

PRELUDE = "#define PY_SSIZE_T_CLEAN\n#include <Python.h>\n#define TT_MODULE\n"
FROM_PYTHON: dict[Type, str] = {INT: "tt_py_int", FLOAT: "tt_py_float", BOOL: "tt_py_bool", STR: "tt_py_str"}
TO_PYTHON: dict[Type, str] = {
    INT: "PyLong_FromLongLong(*{v})",
    FLOAT: "PyFloat_FromDouble(*{v})",
    BOOL: "PyBool_FromLong(*{v})",
    STR: "PyUnicode_DecodeUTF8(({v})->ptr, ({v})->len, NULL)",
}
TAKEN = (
    "a module function takes and returns int, float, bool, str, and lists, dicts, tuples and optionals of them, "
    "and may return None, for now"
)


def exported(prog: Program) -> list[Func]:
    if prog.exports is not None:
        return [prog.funcs[name] for name in prog.exports]
    return [f for f in prog.funcs.values() if f.owner is None and not f.name.startswith("_")]


def check_signature(func: Func) -> None:
    for p in func.params:
        if p.mode == Mode.INOUT or not crosses(p.type):
            what = "inout" if p.mode == Mode.INOUT else show(p.type)
            raise error_at(func.node, f"`{func.name}` cannot be called from Python: `{p.name}` is {what}; {TAKEN}")
    if func.ret != NONE and not crosses(func.ret):
        raise error_at(func.node, f"`{func.name}` cannot be called from Python: it returns {show(func.ret)}; {TAKEN}")


def crosses(t: Type) -> bool:
    return made_of(t, SCALARS, ListT | DictT | OptT | TupleT)


def to_python(t: Type, v: str) -> str:
    if t in TO_PYTHON:
        return TO_PYTHON[t].format(v=v)
    return f"tt_py_of_{mangle(t)}({v})"


def filled(setter: str, index: str, item: str) -> str:
    return f"x = {item}; if (!x) {{ Py_DECREF(r); return NULL; }} {setter}(r, {index}, x); "


def created(make: str, fill: str) -> str:
    return f"PyObject *r = {make}, *x; if (!r) return NULL; {fill}return r;"


def to_python_body(t: Type) -> str:
    if isinstance(t, OptT):
        return f"if (!v->has) return Py_NewRef(Py_None); return {to_python(t.inner, '&v->val')};"
    if isinstance(t, DictT):
        key, value = to_python(t.key, "&v->keys.data[i]"), to_python(t.value, "&v->vals.data[i]")
        fill = (
            f"for (int64_t i = 0; i < v->keys.len; i++) {{ PyObject *k = {key}; x = k ? {value} : NULL; "
            "int bad = !x || PyDict_SetItem(r, k, x) < 0; Py_XDECREF(k); Py_XDECREF(x); "
            "if (bad) { Py_DECREF(r); return NULL; } } "
        )
        return created("PyDict_New()", fill)
    if isinstance(t, ListT):
        fill = filled("PyList_SET_ITEM", "i", to_python(t.elem, "&v->data[i]"))
        return created("PyList_New(v->len)", f"for (int64_t i = 0; i < v->len; i++) {{ {fill}}} ")
    assert isinstance(t, TupleT)
    fills = [filled("PyTuple_SET_ITEM", str(k), to_python(e, f"&v->f{k}")) for k, e in enumerate(t.elems)]
    return created(f"PyTuple_New({len(t.elems)})", "".join(fills))


def from_python(t: Type, at: str, o: str, out: str) -> str:
    return f"{FROM_PYTHON.get(t) or 'tt_py_into_' + mangle(t)}({at}, {o}, {out})"


def dropped(owned: list[tuple[Type, str]]) -> str:
    return " ".join(drop(t, place) for t, place in owned if not is_copy(t))


def from_tuple(t: TupleT) -> str:
    out = [f'if (!tt_py_tuple_of(at, "{show(t)}", o, {len(t.elems)})) return 0;']
    for k, e in enumerate(t.elems):
        undo = dropped([(t.elems[j], f"&out->f{j}") for j in range(k)])
        item = from_python(e, f"&in{k}", f"PyTuple_GET_ITEM(o, {k})", f"&out->f{k}")
        out.append(f"tt_py_at in{k} = {{.up = at, .item = {k}}}; if (!{item}) {{ {undo} return 0; }}")
    return " ".join([*out, "return 1;"])


def from_dict(t: DictT) -> str:
    m, undo = mangle(t), dropped([(t.key, "&key")])
    key, value = from_python(t.key, "&kat", "k", "&key"), from_python(t.value, "&vat", "x", "&val")
    return (
        f'if (!PyDict_Check(o)) return tt_py_wrong(at, "{show(t)}", o); '
        f"{ctype(t)} r = ({ctype(t)}){{0}}; Py_ssize_t pos = 0; PyObject *k, *x; "
        f"while (PyDict_Next(o, &pos, &k, &x)) {{ {ctype(t.key)} key; {ctype(t.value)} val; "
        'tt_py_at kat = {.up = at, .step = "key", .key = k}, vat = {.up = at, .step = "value of key", .key = k}; '
        f"if (!{key}) {{ tt_drop_{m}(&r); return 0; }} "
        f"if (!{value}) {{ {undo} tt_drop_{m}(&r); return 0; }} tt_put_{m}(&r, key, val); }} *out = r; return 1;"
    )


def from_python_body(t: Type) -> str:
    if isinstance(t, OptT):
        inner = from_python(t.inner, "&self", "o", "&out->val")
        return (
            f"if (o == Py_None) {{ *out = ({ctype(t)}){{0}}; return 1; }} "
            f"tt_py_at self = *at; self.or_none = true; out->has = true; return {inner};"
        )
    if isinstance(t, DictT):
        return from_dict(t)
    if isinstance(t, TupleT):
        return from_tuple(t)
    assert isinstance(t, ListT)
    m, item = mangle(t), from_python(t.elem, "&in", "PyList_GET_ITEM(o, i)", "&r.data[i]")
    return (
        f'if (!PyList_Check(o)) return tt_py_wrong(at, "{show(t)}", o); '
        f"Py_ssize_t n = PyList_GET_SIZE(o); {ctype(t)} r = tt_new_{m}(n); "
        f"for (Py_ssize_t i = 0; i < n; i++) {{ tt_py_at in = {{.up = at, .item = i}}; "
        f"if (!{item}) {{ r.len = i; tt_drop_{m}(&r); return 0; }} }} r.len = n; *out = r; return 1;"
    )


def containers(roots: list[Type]) -> list[Type]:
    seen: list[Type] = []

    def visit(t: Type) -> None:
        for part in components(t):
            visit(part)
        if t not in SCALARS and t not in seen:
            seen.append(t)

    for root in roots:
        visit(root)
    return seen


def converters(funcs: list[Func]) -> list[str]:
    params = containers([p.type for f in funcs for p in f.params])
    results = containers([f.ret for f in funcs if f.ret != NONE])
    return [
        *(
            f"static int tt_py_into_{mangle(t)}(const tt_py_at *at, PyObject *o, {ctype(t)} *out) {{ "
            f"{from_python_body(t)} }}"
            for t in params
        ),
        *(f"static PyObject *tt_py_of_{mangle(t)}({ctype(t)} *v) {{ {to_python_body(t)} }}" for t in results),
    ]


def default_value(t: Type, value: ast.expr) -> str:
    if isinstance(t, OptT):
        empty = isinstance(value, ast.Constant) and value.value is None
        return f"({ctype(t)}){{0}}" if empty else f"({ctype(t)}){{true, {default_value(t.inner, value)}}}"
    if isinstance(t, TupleT):
        assert isinstance(value, ast.Tuple)
        items = ", ".join(default_value(e, v) for e, v in zip(t.elems, value.elts, strict=True))
        return f"({ctype(t)}){{{items}}}"
    assert isinstance(value, ast.Constant)
    v = value.value
    return constant(float(v) if t == FLOAT and isinstance(v, int) else v)


def conversion(func: Func, k: int, converted: list[tuple[Type, str]]) -> list[str]:
    p, local = func.params[k], f"_{k + 1}"
    fail = " ".join([dropped(converted), "return NULL;"])
    at = f'const tt_py_at at{k} = {{.fn = "{func.name}", .name = "{p.name}"}};'
    convert = f"if (!{from_python(p.type, f'&at{k}', f'given[{k}]', '&' + local)}) {{ {fail} }}"
    if p.default is None:
        return [f"{ctype(p.type)} {local};", at, convert]
    return [
        f"{ctype(p.type)} {local};",
        at,
        f"if (given[{k}]) {{ {convert} }} else {local} = {default_value(p.type, p.default)};",
    ]


def wrapper(func: Func, body: Body) -> str:
    n, required = len(func.params), sum(p.default is None for p in func.params)
    names = ", ".join(f'"{p.name}"' for p in func.params) or "NULL"
    lines = [
        f"static PyObject *tt_py_fn_{func.name}(PyObject *self, PyObject *const *args, Py_ssize_t nargs, "
        "PyObject *kw) {",
        f"static const char *const names[] = {{{names}}};",
        f"PyObject *given[{max(n, 1)}];",
        f'if (!tt_py_bind("{func.name}", names, {n}, {required}, args, nargs, kw, given)) return NULL;',
        "tt_find_stack_floor();",
    ]
    converted: list[tuple[Type, str]] = []
    for k in range(n):
        lines += conversion(func, k, converted)
        converted.append((func.params[k].type, f"&_{k + 1}"))
    owned = [c for c, p in zip(converted, func.params, strict=True) if p.mode != Mode.OWN]
    args = ", ".join(f"&_{i}" if body.locals[i].ref else f"_{i}" for i in range(1, n + 1))
    call = f"{c_function(func.name)}({args});"
    lines.append(call if func.ret == NONE else f"{ctype(func.ret)} r = {call}")
    lines.append(dropped(owned))
    lines.append("if (tt_unwinding) return tt_py_raise();")
    if func.ret == NONE:
        lines.append("return tt_py_result(Py_NewRef(Py_None));")
        return "\n    ".join(lines) + "\n}"
    lines.append(f"PyObject *o = {to_python(func.ret, '&r')};")
    lines.append(dropped([(func.ret, "&r")]))
    lines.append("return tt_py_result(o);")
    return "\n    ".join(lines) + "\n}"


def module_init(name: str, funcs: list[Func]) -> str:
    rows = [
        f'{{"{f.name}", (PyCFunction)(void (*)(void))tt_py_fn_{f.name}, METH_FASTCALL | METH_KEYWORDS, NULL}},'
        for f in funcs
    ]
    return "\n".join(
        [
            "static PyMethodDef tt_py_methods[] = {",
            *rows,
            "{NULL, NULL, 0, NULL}};",
            "static struct PyModuleDef tt_py_module = {",
            f'PyModuleDef_HEAD_INIT, .m_name = "{name}", .m_size = -1, .m_methods = tt_py_methods}};',
            f"PyMODINIT_FUNC PyInit_{name}(void) {{",
            "tt_out_sink = tt_py_write;",
            "return PyModule_Create(&tt_py_module); }",
        ]
    )


def extension_source(prog: Program, bodies: list[Body], name: str) -> str:
    funcs = exported(prog)
    for func in funcs:
        check_signature(func)
    by_name = {body.name: body for body in bodies}
    glue = [files("typethon").joinpath("extension.h").read_text()]
    glue += converters(funcs)
    glue += [wrapper(f, by_name[f.name]) for f in funcs]
    glue.append(module_init(name, funcs))
    return PRELUDE + generate(prog, bodies, entry=False) + "\n".join(glue) + "\n"
