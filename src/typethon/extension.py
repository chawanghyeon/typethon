import ast
from importlib.resources import files

from typethon.c_types import ctype, drop
from typethon.emit_c import c_function, constant, generate
from typethon.errors import error_at
from typethon.mir import Body
from typethon.program import Func, Program
from typethon.types import BOOL, FLOAT, INT, NONE, STR, Mode, Type, is_copy, show

PRELUDE = "#define PY_SSIZE_T_CLEAN\n#include <Python.h>\n#define TT_MODULE\n"
INTO: dict[Type, str] = {INT: "tt_py_int", FLOAT: "tt_py_float", BOOL: "tt_py_bool", STR: "tt_py_str"}
FROM: dict[Type, str] = {
    NONE: "Py_NewRef(Py_None)",
    INT: "PyLong_FromLongLong(r)",
    FLOAT: "PyFloat_FromDouble(r)",
    BOOL: "PyBool_FromLong(r)",
    STR: "tt_py_from_str(&r)",
}
TAKEN = "a module function takes and returns int, float, bool and str for now"


def exported(prog: Program) -> list[Func]:
    if prog.exports is not None:
        return [prog.funcs[name] for name in prog.exports]
    return [f for f in prog.funcs.values() if f.owner is None and not f.name.startswith("_")]


def check_signature(func: Func) -> None:
    for p in func.params:
        if p.mode == Mode.INOUT or p.type not in INTO:
            what = "inout" if p.mode == Mode.INOUT else show(p.type)
            raise error_at(func.node, f"`{func.name}` cannot be called from Python: `{p.name}` is {what}; {TAKEN}")
    if func.ret not in FROM:
        raise error_at(func.node, f"`{func.name}` cannot be called from Python: it returns {show(func.ret)}; {TAKEN}")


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
    lines.append(f"return tt_py_result({FROM[func.ret]});")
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
    glue += [wrapper(f, by_name[f.name]) for f in funcs]
    glue.append(module_init(name, funcs))
    return PRELUDE + generate(prog, bodies, entry=False) + "\n".join(glue) + "\n"
