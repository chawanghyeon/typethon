from typethon.codegen.c_definitions import prototype
from typethon.codegen.c_names import crossing_name, ctype
from typethon.codegen.callables import argument_type, block_type, returned
from typethon.codegen.exports import changing, holds_changing
from typethon.codegen.python_values import from_python, local_type, to_python
from typethon.codegen.values import zero
from typethon.middle.callables import gives_future
from typethon.middle.types import NONE, BoxFnT, FnT, Type, diverges, is_copy


def read_result(ret: Type) -> str:
    if diverges(ret):
        return 'if (o) tt_py_wrong(&at, "NoReturn", o);'
    if ret == NONE:
        checked = '(o == Py_None || tt_py_wrong(&at, "None", o))'
        return f"if (o && {checked}) {{ Py_DECREF(o); tt_call_back(kept); return; }}"
    read = from_python(ret, "&at", "o", "&r")
    return f"{ctype(ret)} r; if (o && {read}) {{ Py_DECREF(o); tt_call_back(kept); return r; }}"


def called_function(t: FnT | BoxFnT) -> str:
    sig, owner = (t, local_type(t)) if isinstance(t, FnT) else (t.sig, block_type(t))
    params = "".join(f", {argument_type(p)} a{i}" for i, p in enumerate(sig.params))
    items = [to_python(p, f"&a{i}" if is_copy(p) else f"a{i}") for i, p in enumerate(sig.params)]
    ready = " && ".join(f"(given[{i}] = {item})" for i, item in enumerate(items)) or "true"
    deep = str(any(map(holds_changing, sig.params))).lower()
    watched = f"PyObject *held = ok ? tt_py_watched(given, {len(items)}, {deep}) : NULL; ok = held != NULL; "
    watched = watched if any(map(changing, sig.params)) else ""
    checked = "if (!tt_py_left_alone(origin, held)) Py_CLEAR(o); " if watched else ""
    begins = "tt_call kept = tt_call_aside();"
    failed = "return;" if sig.ret == NONE else f"return {zero(sig.ret)};"
    return (
        f"static {returned(sig.ret)} tt_py_call_{crossing_name(t)}({ctype(sig)} *self{params}) {{ "
        f"PyObject *origin = (({owner} *)self)->origin, *given[{max(len(items), 1)}] = {{NULL}}; "
        f"{begins} bool ok = {ready}; {watched}PyObject *o = tt_py_called(origin, given, {len(items)}, ok); {checked}"
        f"const tt_py_at at = {{.key = origin, .exact = true}}; {read_result(sig.ret)} "
        f"Py_XDECREF(o); tt_call_back(kept); tt_py_pass(); {failed} }}"
    )


def freed_function(t: BoxFnT) -> str:
    return (
        f"static void tt_py_free_{crossing_name(t)}(void *p) {{ {block_type(t)} *b = p; PyObject *o = b->origin; "
        "tt_free(b); tt_py_let_go(o); }"
    )


def python_functions(types: list[Type]) -> tuple[list[str], list[str]]:
    lent = [t for t in types if isinstance(t, FnT)]
    kept = [t for t in types if isinstance(t, BoxFnT) and not gives_future(t)]
    structs = [f"typedef struct {{ {ctype(t)} head; PyObject *origin; }} {local_type(t)};" for t in lent]
    defs = [*map(called_function, [*lent, *kept]), *map(freed_function, kept)]
    return [*structs, *map(prototype, defs)], defs
