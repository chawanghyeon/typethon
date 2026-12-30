import ast
import json
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass

from typethon.codegen.c_names import c_function, ctype, mangle
from typethon.codegen.emit_func import value_name
from typethon.codegen.exports import (
    changing,
    given_default,
    holds_changing,
    kept_default,
    mirrored,
    outside_name,
    plain_value,
    twin_of,
    written_class,
)
from typethon.codegen.intrinsics import c_string, constant, number_constant
from typethon.codegen.module_uses import ModuleUses
from typethon.codegen.python_coroutines import Driven
from typethon.codegen.python_iterators import Kept, Walker
from typethon.codegen.python_values import dropped, from_python, lent, local_type, running, to_python, value_of
from typethon.codegen.values import declared_type, held_as, zero
from typethon.middle.function_names import python_method
from typethon.middle.program import Func, Param, ParamKind, positional_params, shown_params
from typethon.middle.special import CLASS_CONSTANT, RETURNS_SELF, SETTER
from typethon.middle.types import (
    JSON_TWIN,
    JSONV,
    NONE,
    ClassT,
    DictT,
    FnT,
    FrozenSetT,
    IterT,
    ListT,
    Mode,
    OptT,
    SetT,
    TupleT,
    Type,
    UnionT,
    VarTupleT,
    is_copy,
    runtime_class,
    union_member,
)
from typethon.mir.body import Body
from typethon.syntax.astutil import tree_text
from typethon.syntax.calls import empty_set
from typethon.syntax.expressions import blank, display_items, is_none
from typethon.syntax.made_names import hidden
from typethon.syntax.statements import python_doc, written_doc

LEAVE = "return NULL;"
PARAM_LETTERS = {ParamKind.POSITIONAL: "p", ParamKind.PACKED: "*", ParamKind.KEYWORD: "k", ParamKind.KWARGS: "&"}
GATHERED = (ParamKind.PACKED, ParamKind.KWARGS)
HIDDEN_LETTER = "-"


@dataclass(frozen=True)
class Entry:
    head: str
    bind: str
    fail: str = LEAVE
    result: str = ""
    by_value: bool = False
    lead: tuple[str, ...] = ()


def lends(p: Param, ref: bool) -> bool:
    return ref and isinstance(p.type, ClassT) and twin_of(p.type) is None


def refilled(p: Param, held: bool) -> bool:
    return p.mode == Mode.INOUT and not held


def refill(p: Param, k: int) -> str:
    if isinstance(p.type, ClassT):
        return f"tt_py_fill_{mangle(p.type)}(given[{k}], &_{k + 1})"
    made = running(p.type, to_python(p.type, f"&_{k + 1}"))
    given = f"(given[{k}], {made}, was{k})"
    if isinstance(p.type, SetT) and not mirrored(p.type.elem):
        return f"tt_py_change_set{given}"
    return f"tt_py_refill_{runtime_class(p.type)}{given}"


def snapshot(p: Param, k: int) -> str:
    if isinstance(p.type, ClassT) and twin_of(p.type) is None:
        return f"tt_py_fields_of(given[{k}], tt_py_names_{mangle(p.type)})"
    return f"tt_py_items_of(given[{k}])"


def listed_values(elem: Type, values: list[ast.expr]) -> str:
    return f"({ctype(elem)}[]){{{', '.join(default_value(elem, value) for value in values)}}}"


def tuple_default(t: Type, value: ast.Tuple) -> str:
    if isinstance(t, TupleT):
        items = ", ".join(default_value(e, v) for e, v in zip(t.elems, value.elts, strict=True))
        return f"({ctype(t)}){{{items}}}"
    assert isinstance(t, VarTupleT)
    return f"tt_listed_{mangle(t)}({listed_values(t.elem, value.elts)}, {len(value.elts)})"


def frozen_default(t: Type, value: ast.Call) -> str:
    assert isinstance(t, FrozenSetT)
    items, displayed = display_items(value.args[0]), str(isinstance(value.args[0], ast.Set)).lower()
    return f"tt_frozen_listed_{mangle(t)}({listed_values(t.elem, items)}, {len(items)}, {displayed})"


def default_value(t: Type, value: ast.expr) -> str:
    if isinstance(t, OptT):
        return zero(t) if is_none(value) else f"tt_some_{mangle(t)}({default_value(t.inner, value)})"
    if isinstance(t, UnionT):
        i = union_member(t, written_class(value))
        assert i is not None
        return held_as(t, t.members[i], default_value(t.members[i], value))
    if t == JSONV:
        text = constant(json.dumps(ast.literal_eval(value), ensure_ascii=False))
        return f"({ctype(t)}){JSON_TWIN.literal.format(text=text)}"
    if empty_set(value) or blank(value):
        return zero(t)
    if isinstance(value, ast.Tuple | ast.Call):
        return tuple_default(t, value) if isinstance(value, ast.Tuple) else frozen_default(t, value)
    assert isinstance(value, ast.Constant)
    return number_constant(t, value.value)


def kept_value(t: Type, kept: Type, name: str) -> str:
    if t == kept:
        return name if is_copy(t) else f"tt_copy_{mangle(t)}(&{name})"
    if isinstance(t, OptT):
        return f"tt_some_{mangle(t)}({kept_value(t.inner, kept, name)})"
    assert isinstance(t, UnionT)
    return held_as(t, kept, kept_value(kept, kept, name))


def left_out(t: Type, value: ast.expr) -> str:
    kept = kept_default(value)
    if kept is None or not isinstance(value, ast.Name):
        return default_value(t, value)
    return kept_value(t, kept, value_name(value.id))


def conversion(at: str, p: Param, k: int, held: bool, fail: str) -> list[str]:
    local = f"_{k + 1}"
    if held:
        assert isinstance(p.type, ClassT)
        borrow = lent(p.type, f"&at{k}", f"given[{k}]", p.mode == Mode.INOUT)
        shared = given_default(p)
        if isinstance(shared, ast.Name):
            return [
                at,
                f"tt_py_object *b{k} = NULL;",
                f"if (given[{k}] && !(b{k} = {borrow})) {{ {fail} }}",
                f"{ctype(p.type)} *{local} = b{k} ? &{value_of(p.type, f'b{k}')} : &{value_name(shared.id)};",
            ]
        return [
            at,
            f"tt_py_object *b{k} = {borrow};",
            f"if (!b{k}) {{ {fail} }}",
            f"{ctype(p.type)} *{local} = &{value_of(p.type, f'b{k}')};",
        ]
    read = from_python(p.type, f"&at{k}", f"given[{k}]", f"&{local}")
    convert = f"if (!{running(p.type, read)}) {{ {fail} }}"
    if refilled(p, held) and isinstance(p.type, DictT):
        convert = f'if (!tt_py_unordered(&at{k}, "{outside_name(p.type)}", given[{k}])) {{ {fail} }} {convert}'
    if refilled(p, held):
        at += f" PyObject *was{k} = {snapshot(p, k)}; if (!was{k}) {{ {fail} }}"
        convert = convert.replace(fail, f"Py_DECREF(was{k}); {fail}")
    default = given_default(p)
    if default is None:
        return [f"{local_type(p.type)} {local};", at, convert]
    return [
        f"{local_type(p.type)} {local};",
        at,
        f"if (given[{k}]) {{ {convert} }} else {local} = {left_out(p.type, default)};",
    ]


def cleared(params: list[Param], done: Collection[int]) -> list[str]:
    return [f"Py_CLEAR(given[{k}]);" for k, p in enumerate(params) if k not in done and p.kind in GATHERED]


def watching(func: Func, held: list[bool], uses: ModuleUses) -> list[int]:
    if not isinstance(func.ret, IterT) and not uses.calls_python(func):
        return []
    read = [k for k, p in enumerate(func.params) if p.mode not in (Mode.INOUT, Mode.OWN) and not held[k]]
    return [k for k in read if changing(each_given(func.params[k]))]


def arguments(
    label: str, params: list[Param], held: list[bool], fail: str = LEAVE, watched: Sequence[int] = ()
) -> tuple[list[str], list[str]]:
    lines = changed_objects(params)
    beside = ", .changed = changed" if lines else ""
    undo: dict[int, str] = {}
    for k in sorted(range(len(params)), key=lambda k: params[k].mode != Mode.INOUT):
        p, borrowed = params[k], held[k]
        failed = " ".join([*cleared(params, undo), *undo.values(), fail])
        if k in watched:
            deep = str(holds_changing(p.type)).lower()
            lines.append(f"PyObject *w{k} = tt_py_watched(&given[{k}], 1, {deep}); if (!w{k}) {{ {failed} }}")
            failed = f"tt_py_unwatch(w{k}); {failed}"
        at = f'const tt_py_at at{k} = {{.fn = "{label}", .name = "{p.name}"{beside}}};'
        lines += conversion(at, p, k, borrowed, failed)
        lines += [f"Py_CLEAR(given[{k}]);"] if p.kind in GATHERED else []
        undone = f"tt_py_release(b{k});" if borrowed else dropped([(p.type, f"&_{k + 1}")])
        undone = f"{undone} Py_DECREF(was{k});" if refilled(p, borrowed) else undone
        undo[k] = f"{undone} tt_py_unwatch(w{k});" if k in watched else undone
    return lines, [undo[k] for k in range(len(params))]


def awaited_first(params: list[Param], held: list[bool], taken: str, fail: str) -> list[str]:
    needs = "".join("-" if not h else "x" if p.mode == Mode.INOUT else "s" for p, h in zip(params, held, strict=True))
    if sum(held) + bool(taken) < 2:
        return []
    uses = taken.partition("(")[2][:-1] if taken else "NULL, 0"
    failed = " ".join([*cleared(params, ()), fail])
    return [f'if (!tt_py_ready(given, "{needs}", {uses})) {{ {failed} }}']


def each_given(p: Param) -> Type:
    if p.kind not in GATHERED:
        return p.type
    return p.type.value if isinstance(p.type, DictT) else p.type.elem if isinstance(p.type, ListT) else p.type


def changed_objects(params: list[Param]) -> list[str]:
    named = [f'{{given[{k}], "{p.name}"}}' for k, p in enumerate(params) if p.mode == Mode.INOUT]
    beside = len(named) > 1 or any(p.mode != Mode.INOUT and changing(each_given(p)) for p in params)
    return [f"const tt_py_changed changed[] = {{{', '.join(named)}, {{NULL, NULL}}}};"] if named and beside else []


@dataclass(frozen=True)
class Call:
    func: Func
    body: Body
    held: list[bool]
    watched: list[int]
    undo: list[str]
    given: str

    def returned(self, unused: str) -> list[str]:
        params = self.func.params
        changed = [(k, p) for k, p in enumerate(params) if refilled(p, self.held[k])]
        late = [*(k for k, _ in changed), *self.watched]
        released = [self.undo[k] for k, p in enumerate(params) if p.mode != Mode.OWN and k not in late]
        if not late:
            return [self.given, *released, "if (tt_unwinding) return tt_py_raise();"]
        writes = [
            *(f"tt_py_unread(&at{k}, w{k})" for k in self.watched),
            *(f"tt_py_untouched(&at{k}, {snapshot(p, k)}, was{k})" for k, p in changed),
            *(refill(p, k) for k, p in changed),
        ]
        return [
            self.given,
            *released,
            "bool raised = tt_unwinding || PyErr_Occurred();",
            "tt_py_held held = tt_py_caught();",
            f"bool written = {' && '.join(writes)};",
            *(self.undo[k] for k in late),
            f"if (!written) {{ {unused}return tt_py_unwritten(held); }}",
            "if (raised) { tt_py_unhold(held); return NULL; }",
        ]

    def outcome(self, result: str) -> list[str]:
        func, decl = self.func, self.body.locals[0]
        if func.ret == NONE:
            gives = "return Py_NewRef(self);" if RETURNS_SELF in vars(func.node) else "Py_RETURN_NONE;"
            return [*self.returned(""), gives]
        if decl.ref is not None or decl.nullable:
            shown = f"PyObject *o = tt_unwinding ? NULL : {lent_result(self.body)};"
            return [shown, *self.returned("Py_XDECREF(o); "), "return o;"]
        unused = dropped([(func.ret, "&r")])
        shown = f"PyObject *o = {result or to_python(func.ret, '&r')};"
        return [*self.returned(f"{unused} " if unused else ""), shown, unused, "return o;"]


def binding(
    label: str, named: list[Param], bound: str | None, slots: int, unspelled: tuple[str, ...] = ()
) -> list[str]:
    names = ", ".join(f'"{p.name}"' for p in named) or "NULL"
    positional = [p for p in positional_params(named) if p.name not in unspelled]
    required = sum(p.default is None for p in positional)

    def letter(p: Param) -> str:
        if p.name in unspelled:
            return HIDDEN_LETTER
        return PARAM_LETTERS[p.kind].upper() if p.default is None else PARAM_LETTERS[p.kind]

    return [
        f"static const char *const names[] = {{{names}}};",
        f'static const tt_py_sig sig = {{"{label}", names, {len(named)}, {required}, {int(bound is not None)}, '
        f'{len(positional)}, "{"".join(map(letter, named))}", "{bound or ""}"}};',
        f"PyObject *given[{max(slots, 1)}];",
    ]


def python_name(func: Func) -> str:
    return f"tt_py_{c_function(func.name)}"


def getter(func: Func) -> str:
    return f"tt_py_prop_{c_function(func.name)}"


def getter_function(func: Func) -> str:
    return (
        f"static PyObject *{getter(func)}(PyObject *self, void *c) {{ "
        f"return {python_name(func)}(self, NULL, 0, NULL); }}"
    )


def assigner(func: Func) -> str:
    return f"tt_py_assign_{c_function(func.name)}"


def assigner_function(func: Func) -> str:
    owner, _, name = func.name.rpartition(".")
    return (
        f"static int {assigner(func)}(PyObject *self, PyObject *value, void *c) {{ "
        f'if (!value) return tt_py_no_deleter("{owner}", "{name.removeprefix(SETTER)}"); '
        f"return tt_py_stored({python_name(func)}(self, &value, 1, NULL)); }}"
    )


def doc_text(written: str | None) -> str:
    doc = python_doc(written)
    return "NULL" if doc is None else c_string(doc)[0]


def getter_row(func: Func, setters: Mapping[str, Func]) -> str:
    doc = doc_text(written_doc(func.node))
    name = func.name.rpartition(".")[2]
    put = assigner(setters[name]) if name in setters else "NULL"
    return f'{{"{name}", {getter(func)}, {put}, {doc}, NULL}},'


def class_constants(funcs: list[Func], type_: str) -> str:
    held = [(f, vars(f.node)[CLASS_CONSTANT][0]) for f in funcs if CLASS_CONSTANT in vars(f.node)]
    lines = [f"{f.name.rpartition('.')[2]} = {tree_text(plain_value(value, [f.ret]))}" for f, value in held]
    return f" || !tt_py_class_constants({type_}, {c_string(chr(10).join(lines))[0]})" if lines else ""


def spelled_param(p: Param) -> str:
    default = given_default(p)
    if default is None:
        return p.name
    text = "..." if empty_set(default) else tree_text(default)
    try:
        ast.literal_eval(text)
    except ValueError:
        text = "..."
    shown = text.encode("ascii", "backslashreplace").decode()
    return f"{p.name}={shown}"


def text_signature(name: str, bound: list[str], params: list[Param], doc: str | None = None) -> str:
    spelled = [p for p in params if not hidden(p.name)]
    if not all(p.name.isascii() for p in spelled):
        return doc_text(doc)
    shown = shown_params(spelled, spelled_param)
    return c_string(f"{name}({', '.join([*bound, *shown])})\n--\n\n{python_doc(doc) or ''}")[0]


BY_NAME = "METH_FASTCALL | METH_KEYWORDS"


def passed_as(func: Func) -> str:
    return f"(PyCFunction)(void (*)(void)){python_name(func)}"


def method_row(func: Func, signature: str | None = None) -> str:
    name = python_method(func.name)
    bound = ["$self" if func.receiver else "$module", "/"]
    signature = signature or text_signature(name, bound, func.params[int(func.receiver) :], written_doc(func.node))
    static = func.decorator == "staticmethod" and name != "__init__"
    flags = f"{BY_NAME}{' | METH_STATIC' if static else ''}"
    return f'{{"{name}", {passed_as(func)}, {flags}, {signature}}},'


def bound_by_dict(self: int) -> str:
    return f"if (!tt_py_bind_dict(&sig, args, kw, given + {self})) return NULL;"


def called_by_name(func: Func) -> Entry:
    return Entry(
        f"static PyObject *{python_name(func)}(PyObject *self, PyObject *const *args, Py_ssize_t nargs, "
        "PyObject *kw) {",
        f"if (!tt_py_bind(&sig, args, nargs, kw, given + {int(func.receiver)})) return NULL;",
    )


def passed_argument(p: Param, k: int, lent: bool) -> str:
    return f"&_{k + 1}{'.head' if isinstance(p.type, FnT) else ''}" if lent else f"_{k + 1}"


def lent_result(body: Body) -> str:
    decl = body.locals[0]
    if not decl.nullable:
        return running(decl.ty, to_python(decl.ty, "r"))
    assert isinstance(decl.ty, OptT)
    shown = running(decl.ty.inner, to_python(decl.ty.inner, "r"))
    return f"(r ? {shown} : Py_NewRef(Py_None))"


def wrapper(func: Func, body: Body, uses: ModuleUses, entry: Entry | None = None) -> str:
    entry = entry or called_by_name(func)
    n, self, lead = len(func.params), int(func.receiver), len(entry.lead)
    counted = func.bound_first
    refs = [d.ref is not None for d in body.locals[lead + 1 : lead + n + 1]]
    held = [
        lends(p, ref) and not (entry.by_value and k < self)
        for k, (p, ref) in enumerate(zip(func.params, refs, strict=True))
    ]
    watched = watching(func, held, uses)
    label = func.qualified.replace(SETTER, "")
    converted, undo = arguments(label, func.params, held, entry.fail, watched)
    taken, given = uses.around([func.name], lasting=isinstance(func.ret, IterT))
    waiting = awaited_first(func.params, held, taken, entry.fail)
    args = [
        passed_argument(p, k, ref and not borrowed)
        for k, (p, ref, borrowed) in enumerate(zip(func.params, refs, held, strict=True))
    ]
    call = f"{c_function(func.name)}({', '.join([*entry.lead, *args])});"
    kept = [
        Kept(p, k, borrowed, ref, k in watched)
        for k, (p, ref, borrowed) in enumerate(zip(func.params, refs, held, strict=True))
    ]
    iterator = (
        Walker(func, kept, uses.holds_library([func.name]), (taken, given)) if isinstance(func.ret, IterT) else None
    )
    driven = Driven(func, kept, entry.lead) if func.coroutine else None
    called = [
        call if func.ret == NONE else f"{declared_type(body.locals[0])} r = {call}",
        *Call(func, body, held, watched, undo, given).outcome(entry.result),
    ]
    if driven:
        called = driven.begun(given)
    elif iterator:
        called = iterator.begun(undo)
    lines = [
        iterator.declared(uses.visits) if iterator else driven.declared() if driven else "",
        entry.head,
        *binding(label, func.params[self:], counted, n, tuple(p.name for p in func.params if hidden(p.name))),
        "given[0] = self;" if self else "",
        entry.bind,
        *waiting,
        *converted,
        f"if (!{taken}) {{ {' '.join([*undo, LEAVE])} }}" if taken else "",
        *called,
    ]
    return "\n    ".join(lines) + "\n}"
