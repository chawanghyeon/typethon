import ast
from importlib.resources import files

from typethon.c_types import ctype, drop, mangle
from typethon.emit_c import c_function, constant, generate
from typethon.errors import error_at
from typethon.mir import Body
from typethon.program import Func, Program
from typethon.types import BOOL, FLOAT, INT, NONE, SCALARS, STR, DictT, ListT, Mode, OptT, TupleT, Type, is_copy, show

PRELUDE = "#define PY_SSIZE_T_CLEAN\n#include <Python.h>\n#define TT_MODULE\n"
INTO: dict[Type, str] = {INT: "tt_py_int", FLOAT: "tt_py_float", BOOL: "tt_py_bool", STR: "tt_py_str"}
TO_PYTHON: dict[Type, str] = {
    INT: "PyLong_FromLongLong(*{v})",
    FLOAT: "PyFloat_FromDouble(*{v})",
    BOOL: "PyBool_FromLong(*{v})",
    STR: "PyUnicode_DecodeUTF8(({v})->ptr, ({v})->len, NULL)",
}
TAKEN = (
    "a module function takes int, float, bool and str, and returns those, None, "
    "and lists, dicts, tuples and optionals of them, for now"
)


def exported(prog: Program) -> list[Func]:
    if prog.exports is not None:
        return [prog.funcs[name] for name in prog.exports]
    return [f for f in prog.funcs.values() if f.owner is None and not f.name.startswith("_")]


def check_signature(func: Func) -> None:
    for p in func.params:
        if p.mode == Mode.INOUT or p.type not in INTO:
            what = "inout" if p.mode == Mode.INOUT else show(p.type)
            raise error_at(func.node, f"`{func.name}` cannot be called from Python: `{p.name}` is {what}; {TAKEN}")
    if func.ret != NONE and not crosses(func.ret):
        raise error_at(func.node, f"`{func.name}` cannot be called from Python: it returns {show(func.ret)}; {TAKEN}")


def parts(t: Type) -> tuple[Type, ...]:
    if isinstance(t, ListT):
        return (t.elem,)
    if isinstance(t, DictT):
        return (t.key, t.value)
    if isinstance(t, OptT):
        return (t.inner,)
    return t.elems if isinstance(t, TupleT) else ()


def crosses(t: Type) -> bool:
    if isinstance(t, ListT | DictT | OptT | TupleT):
        return all(map(crosses, parts(t)))
    return t in SCALARS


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


def converters(roots: list[Type]) -> list[str]:
    seen: list[Type] = []

    def visit(t: Type) -> None:
        for part in parts(t):
            visit(part)
        if t not in TO_PYTHON and t not in seen:
            seen.append(t)

    for root in roots:
        visit(root)
    return [f"static PyObject *tt_py_of_{mangle(t)}({ctype(t)} *v) {{ {to_python_body(t)} }}" for t in seen]


def default_value(t: Type, value: ast.expr) -> str:
    assert isinstance(value, ast.Constant)
    v = value.value
    return constant(float(v) if t == FLOAT and isinstance(v, int) else v)


def conversion(func: Func, k: int, owned: list[str]) -> list[str]:
    p, local = func.params[k], f"_{k + 1}"
    fail = " ".join([*(drop(STR, "&" + o) for o in owned), "return NULL;"])
    convert = f'if (!{INTO[p.type]}("{func.name}", "{p.name}", given[{k}], &{local})) {{ {fail} }}'
    if p.default is None:
        return [f"{ctype(p.type)} {local};", convert]
    return [
        f"{ctype(p.type)} {local};",
        f"if (given[{k}]) {{ {convert} }} else {local} = {default_value(p.type, p.default)};",
    ]


def wrapper(func: Func, body: Body) -> str:
    n, required = len(func.params), sum(p.default is None for p in func.params)
    names = ", ".join(f'"{p.name}"' for p in func.params) or "NULL"
    lines = [
        f"static PyObject *tt_py_{func.name}(PyObject *self, PyObject *const *args, Py_ssize_t nargs, PyObject *kw) {{",
        f"static const char *const names[] = {{{names}}};",
        f"PyObject *given[{max(n, 1)}];",
        f'if (!tt_py_bind("{func.name}", names, {n}, {required}, args, nargs, kw, given)) return NULL;',
        "tt_find_stack_floor();",
    ]
    owned: list[str] = []
    for k in range(n):
        lines += conversion(func, k, owned)
        if not is_copy(func.params[k].type) and func.params[k].mode != Mode.OWN:
            owned.append(f"_{k + 1}")
    args = ", ".join(f"&_{i}" if body.locals[i].ref else f"_{i}" for i in range(1, n + 1))
    call = f"{c_function(func.name)}({args});"
    lines.append(call if func.ret == NONE else f"{ctype(func.ret)} r = {call}")
    lines += [drop(STR, "&" + o) for o in owned]
    lines.append("if (tt_unwinding) return tt_py_raise();")
    if func.ret == NONE:
        lines.append("return tt_py_result(Py_NewRef(Py_None));")
        return "\n    ".join(lines) + "\n}"
    lines.append(f"PyObject *o = {to_python(func.ret, '&r')};")
    lines += [] if is_copy(func.ret) else [drop(func.ret, "&r")]
    lines.append("return tt_py_result(o);")
    return "\n    ".join(lines) + "\n}"


def module_init(name: str, funcs: list[Func]) -> str:
    rows = [
        f'{{"{f.name}", (PyCFunction)(void (*)(void))tt_py_{f.name}, METH_FASTCALL | METH_KEYWORDS, NULL}},'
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
    glue += converters([f.ret for f in funcs if f.ret != NONE])
    glue += [wrapper(f, by_name[f.name]) for f in funcs]
    glue.append(module_init(name, funcs))
    return PRELUDE + generate(prog, bodies, entry=False) + "\n".join(glue) + "\n"
