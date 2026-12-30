from dataclasses import replace

from typethon.codegen.c_names import ctype, mangle
from typethon.codegen.exports import ThrownClass, written_params
from typethon.codegen.module_uses import ModuleUses
from typethon.codegen.outside_objects import made_of
from typethon.codegen.python_calls import (
    assigner_function,
    called_by_name,
    class_constants,
    getter_function,
    getter_row,
    method_row,
    text_signature,
    wrapper,
)
from typethon.codegen.python_values import dropped, from_python, reader_head, to_python
from typethon.codegen.special_slots import special_entry, special_row
from typethon.middle.program import Func, Program
from typethon.middle.special import ARGS_FORM, ARGS_HIDDEN, ARGS_TEXT
from typethon.middle.types import BYTES, STR, Type
from typethon.mir.body import Body


def said(v: str) -> str:
    return f"{v}->f_{ARGS_TEXT}, {v}->f_{ARGS_FORM}"


def filler(c: ThrownClass) -> str:
    m = mangle(c.type)
    sets = [f'tt_py_put(self, "{name}", {to_python(ft, f"&v->f_{name}")})' for name, ft in c.fields.items()]
    made = {name: made_of(ft, f"&v->f_{name}", "self") for name, ft in c.made.items()}
    sets += [f'tt_py_put_installed(self, "{name}", {value})' for name, value in made.items()]
    names = "".join(f'"{name}", ' for name in c.fields)
    return (
        f"static const char *const tt_py_names_{m}[] = {{{names}NULL}};\n"
        f"static bool tt_py_fill_{m}(PyObject *self, {ctype(c.type)} *v) {{ (void)v; "
        f"return {' && '.join(sets) or 'true'}; }}"
    )


def reading(c: ThrownClass, name: str, ft: Type, out: str, undo: str) -> str:
    texts = {ARGS_TEXT: "((PyTypeObject *)PyExc_BaseException)->tp_str(o)", ARGS_FORM: "PyUnicode_New(0, 0)"}
    empty = {STR: "PyUnicode_New(0, 0)", BYTES: "PyBytes_FromStringAndSize(NULL, 0)"}.get(ft, "") if c.adopted else ""
    read = f'tt_py_given(o, "{name}", {empty})' if empty else f'PyObject_GetAttrString(o, "{name}")'
    value = texts.get(name) or read
    return (
        f'PyObject *x_{name} = {value}; const tt_py_at in_{name} = {{.name = "{c.type.name}.{name}"}}; '
        f"if (!x_{name} || !{from_python(ft, f'&in_{name}', f'x_{name}', out)}) "
        f"{{ Py_XDECREF(x_{name}); {undo} return 0; }} Py_DECREF(x_{name});"
    )


def reader(c: ThrownClass) -> str:
    read: list[tuple[Type, str]] = []
    steps: list[str] = []
    for name, ft in [*((name, STR) for name in ARGS_HIDDEN), *c.fields.items()]:
        out = f"&out->f_{name}"
        steps.append(reading(c, name, ft, out, dropped(read)))
        read.append((ft, out))
    return f"{reader_head(c.type)} {{ {' '.join(steps)} return 1; }}"


def settled(shown: Func, uses: ModuleUses) -> str:
    taken, given = uses.around([shown.name])
    settle = "tt_settle_text(e);"
    return f"if ({taken}) {{ {settle} {given} }} else PyErr_Clear();" if taken else settle


def raiser(c: ThrownClass, uses: ModuleUses) -> str:
    m = mangle(c.type)
    settle = settled(c.kept_text, uses) if c.kept_text else ""
    text = "e->text, tt_no_str()" if c.kept_text else said("v")
    names = "".join(f'"{name}", ' for name in c.given)
    args = f" && tt_py_told_args(o, (const char *const[]){{{names}NULL}}, e->text)" if names else ""
    kept = args if c.whole else " && (e->outside || tt_py_keep_raised(o, e))"
    fresh = (
        made_of(c.type, "v", "type")
        if c.maker
        else f"tt_py_{'library_instance' if c.given else 'instance'}(type, {text})"
    )
    made = f"e->outside ? Py_NewRef((PyObject *)e->outside) : {fresh}"
    filled = f"tt_py_fill_{m}(o, v){kept}"
    ready = f"(!e->outside || ({filled}))" if c.maker else f"({filled})"
    return (
        f"static PyObject *tt_py_thrown_{m}(PyObject *type, tt_exception *e) {{ "
        f"{ctype(c.type)} *v = ({ctype(c.type)} *)e->data; {settle} PyObject *o = {made}; "
        f"if (o && !{ready}) Py_CLEAR(o); return o; }}"
    )


def catcher(c: ThrownClass) -> str:
    m, ct = mangle(c.type), ctype(c.type)
    read = f"{ct} v; if (!tt_py_into_{m}(NULL, o, &v)) return false; tt_throw_{m}(v, 0); return true;"
    fields = list(c.fields.items())
    held = [(ft, f"&v_{name}") for name, ft in fields]
    came = " ".join(
        f"{ctype(ft)} v_{name}; {reading(c, name, ft, f'&v_{name}', f'{dropped(held[:k])} Py_DECREF(kept);')}"
        for k, (name, ft) in enumerate(fields)
    )
    fresh = " ".join(f"{dropped([(ft, f'&v->f_{name}')])} v->f_{name} = v_{name};" for name, ft in fields)
    found = f'PyObject *kept = tt_py_kept_of(o, "{c.type.name}"); if (!kept) return false;'
    kept = f"{found} {came} {ct} *v = tt_py_raise_kept(kept); (void)v; {fresh} return true;"
    return f"static bool tt_py_catch_{m}(PyObject *o) {{ {read if c.whole else kept} }}"


def initializing(c: ThrownClass, init: Func, body: Body, uses: ModuleUses) -> list[str]:
    m = mangle(c.type)
    restarted = "" if any(p.name in ARGS_HIDDEN for p in init.params) else f"tt_py_restart(self, {said('v')}) && "
    made = (
        f"static PyObject *tt_py_made_{m}(PyObject *self, {ctype(c.type)} *v) {{ "
        f"return {restarted}tt_py_fill_{m}(self, v) ? Py_NewRef(Py_None) : NULL; }}"
    )
    entry = replace(called_by_name(init), result=f"tt_py_made_{m}(self, &r)")
    return [made, wrapper(init, body, uses, entry)]


def initializer_row(init: Func) -> str:
    return method_row(init, text_signature("__init__", ["$self", "/"], written_params(init)))


def raised_class(c: ThrownClass, bodies: dict[str, Body], uses: ModuleUses) -> list[str]:
    m = mangle(c.type)
    getters = [f for f in c.methods if f.decorator == "property"]
    rows = [special_row(f) for f in c.methods if f not in getters]
    rows += [initializer_row(c.init)] if c.init else []
    called = [*c.methods, *c.setters.values()]
    return [
        filler(c),
        *([reader(c)] if c.whole else []),
        catcher(c),
        raiser(c, uses),
        *(initializing(c, c.init, bodies[c.init.name], uses) if c.init else []),
        *(wrapper(f, bodies[f.name], uses, replace(special_entry(f), by_value=True)) for f in called),
        *map(getter_function, getters),
        *map(assigner_function, c.setters.values()),
        f"static PyMethodDef tt_py_methods_{m}[] = {{{' '.join(rows)} {{NULL, NULL, 0, NULL}}}};",
        f"static PyGetSetDef tt_py_fields_{m}[] = {{{' '.join(getter_row(f, c.setters) for f in getters)} "
        "{NULL, NULL, NULL, NULL, NULL}};",
    ]


def raisers(prog: Program, thrown: dict[str, ThrownClass]) -> list[str]:
    if not thrown:
        return []
    named = [mangle(thrown[e].type) if e in thrown else None for e in prog.exceptions]
    tables = (("tt_py_thrown", "raisers", "tt_py_thrown_"), ("tt_py_reader", "readers", "tt_py_catch_"))
    return [
        f"static const {kind} tt_py_{table}[] = {{{', '.join(f'{head}{m}' if m else 'NULL' for m in named)}}};"
        for kind, table, head in tables
    ]


def extended(thrown: dict[str, ThrownClass], name: str, type_: str) -> str:
    if name not in thrown:
        return ""
    m = mangle(thrown[name].type)
    extends = f" || !tt_py_extend({type_}, tt_py_methods_{m}, tt_py_fields_{m})"
    return extends + class_constants(thrown[name].methods, type_)
