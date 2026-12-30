from typethon.codegen.c_names import c_function, ctype, mangle
from typethon.codegen.exports import Crossing
from typethon.codegen.python_values import dropped, to_python
from typethon.middle.program import Func, Program
from typethon.middle.types import ClassT, OptT, Type


def made_of(t: Type, at: str, owner: str) -> str:
    if isinstance(t, OptT):
        return f"(({at})->has ? {made_of(t.inner, f'tt_val_{mangle(t)}({at})', owner)} : Py_NewRef(Py_None))"
    return f"tt_py_left_{mangle(t)}({at}, {owner})"


def maker(t: ClassT, func: Func) -> str:
    m, ret = mangle(t), func.ret
    values = f"{ctype(ret)} r = {c_function(func.name)}(v); if (tt_unwinding) return tt_py_raise();"
    made = f"PyObject *given = {to_python(ret, '&r')}; {dropped([(ret, '&r')])}"
    call = f"PyObject *o = given ? PyObject_CallFunctionObjArgs(tt_py_maker_{m}, owner, given, NULL) : NULL;"
    return (
        f"static PyObject *tt_py_maker_{m};\nstatic PyObject *tt_py_left_{m}({ctype(t)} *v, PyObject *owner) {{ "
        f"{values} {made} {call} Py_XDECREF(given); return o; }}"
    )


def makers(crossing: Crossing) -> list[str]:
    return [maker(t, func) for t, func in crossing.makers.items()]


def makers_source(prog: Program, crossing: Crossing) -> tuple[str, list[str], list[str]]:
    known = list(crossing.makers)
    sources = [prog.class_rules[t.name].outside.replace("$made", f"made_{mangle(t)}") for t in known]
    names = [f"made_{mangle(t)}" for t in known]
    return "\n".join(sources), names, [f"&tt_py_maker_{mangle(t)}" for t in known]
