import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, error_at, help_only
from typethon.middle.library import MAKE, QUALIFIER
from typethon.middle.program import Func, Intrinsic, Param, field_params
from typethon.middle.types import LOST, PRIMS, EnumT, Mode, NewT, Type, members_of
from typethon.syntax.astutil import placed, source_text, stands_for
from typethon.syntax.expressions import dotted_name
from typethon.syntax.new_nodes import called, loaded
from typethon.typeck.annotations import named_type, record_type
from typethon.typeck.arguments import (
    bind_call,
    called_result,
    no_keywords,
    passed_mode,
    rewritten_call,
    strict_arguments,
    typed_arguments,
)
from typethon.typeck.assignments import copy_borrowed
from typethon.typeck.bare_types import note_bare
from typethon.typeck.distinct import read_as_base
from typethon.typeck.exception_values import new_exception
from typethon.typeck.generics import call_generic
from typethon.typeck.inferred_params import learn_arguments
from typethon.typeck.lineage import of_library
from typethon.typeck.method_calls import base_type
from typethon.typeck.narrowing import kill_paths, path_key
from typethon.typeck.native_calls import prepare_arguments
from typethon.typeck.open_fields import opened
from typethon.typeck.places import is_variable_place
from typethon.typeck.state import FnCtxt
from typethon.typeck.variables import names_exception
from typethon.typeck.variants import variant


def qualified_name(callee: Func) -> str:
    name = callee.node.name
    return f"{callee.owner}.{name}" if callee.owner else name


def named_value(cx: FnCtxt, e: ast.Call, name: str) -> Type:
    if names_exception(cx, name):
        return new_exception(cx, e, name)
    if name in cx.new_types and cx.libraries.distinct_named(name) is not None:
        return distinct_new(cx, e, name)
    t = EnumT(name) if name in cx.enums else named_type(cx, name)
    assert isinstance(t, EnumT | NewT)
    if name in cx.enums and cx.enums[name].data:
        raise error_at(
            e,
            Code.INVALID_CALL,
            f"`{name}` has tuple, float or `__init__` values, so a member is looked up by name",
            help_only(f'write `{name}["NAME"]`'),
        )
    no_keywords(e)
    if isinstance(t, EnumT) and len(e.args) == 1 and is_variable_place(cx, e.args[0]):
        member = as_member(cx, e, e.args[0], t)
        if member is not None:
            return rewritten_call(cx, e, member)
    typed_arguments(
        cx, e, [(cx.enums[name].value_type() if isinstance(t, EnumT) else PRIMS[t.name], Mode.READ)], f"`{name}`"
    )
    cx.calls[e] = t if isinstance(t, EnumT) else Intrinsic(t.name)
    return t


def as_member(cx: FnCtxt, e: ast.Call, given: ast.expr, t: EnumT) -> ast.expr | None:
    held = members_of(base_type(cx, given))
    if t not in held:
        return None
    if len(held) == 1:
        return cx.bindings.copied(given)
    test = called("isinstance", [cx.bindings.copied(given), loaded(t.name, e)], e)
    return placed(ast.IfExp(test, cx.bindings.copied(given), called(t.name, [given], e)), e)


def written_callee(cx: FnCtxt, e: ast.Call, name: str) -> str:
    written = stands_for(e)
    made = name in cx.errors.shown or not name[0].isalpha()
    if not made or not isinstance(written, ast.Call):
        return name
    func = written.func
    return func.attr if isinstance(func, ast.Attribute) and not dotted_name(func) else source_text(func)


def call_named(cx: FnCtxt, e: ast.Call, name: str) -> Type:
    callee = cx.funcs.get(name) or (None if e in cx.assembled else cx.funcs.get(f"{name}.__init__"))
    if e in cx.only_read and (callee is None or callee.name == f"{name}.__init__"):
        copy_borrowed(cx, e, callee)
    if callee is not None:
        callee = variant(cx, e, callee)
        return invoke(cx, e, callee, callee.params, f"`{written_callee(cx, e, name)}`")
    return construct(cx, e, name)


def construct(cx: FnCtxt, e: ast.Call, name: str) -> Type:
    if name in cx.record_nodes:
        t = record_type(cx, name)
        parts = zip(t.names, t.elems, cx.record_defaults[name], strict=True)
        bind_call(
            cx, e, [Param(part, ft, Mode.OWN, default) for part, ft, default in parts], f"`{name}`", f"{name}.__new__"
        )
        typed_arguments(cx, e, [(ft, Mode.OWN) for ft in t.elems], f"`{name}`")
        cx.calls[e] = t
        return t
    if e in cx.assembled:
        assemble(cx, e, name)
    else:
        cls = cx.classes[name]
        bind_call(cx, e, field_params(cls), f"`{name}`", f"{name}.__init__")
        typed_arguments(cx, e, [(t, Mode.OWN) for t in cls.fields.values()], f"`{name}`")
    return new_object(cx, e, name)


def assemble(cx: FnCtxt, e: ast.Call, name: str) -> None:
    kill_paths(cx, {path_key(cx, a) for a in e.args}, set())
    fields, failed = cx.classes[name].fields, list[CompileError]()
    for field, a in zip(cx.constructed[name], e.args, strict=True):
        try:
            if not opened(cx, name, field, a):
                t = cx.enter.expr(cx, a, None, Mode.OWN)
                fields[field] = t if fields.get(field, LOST) == LOST else fields[field]
        except CompileError as error:
            fields.setdefault(field, LOST)
            failed.append(error)
    if failed:
        raise CompileError(*(d for error in failed for d in error.diagnostics))


def new_object(cx: FnCtxt, e: ast.Call, name: str) -> Type:
    made = cx.libraries.object_type(name)
    cx.calls[e] = made
    return made


def refuse_blocking(cx: FnCtxt, e: ast.Call, callee: Func) -> None:
    refusal = cx.libraries.blocking.get(callee.name)
    if refusal is not None and cx.current().asynchronous:
        raise error_at(e, Code.INVALID_ASYNC, refusal.reason, help_only(refusal.advice or ""))


def invoke(cx: FnCtxt, e: ast.Call, callee: Func, params: list[Param], what: str) -> Type:
    refuse_blocking(cx, e, callee)
    prepare_arguments(cx, e, callee)
    if callee.patterns and callee.template is None:
        return call_generic(cx, e, callee, params)
    bind_call(cx, e, params, what, qualified_name(callee))
    given = cx.arguments.get(e, e.args)
    learn_arguments(cx, callee, params, given)
    for a, p in zip(given, params, strict=False):
        passed_mode(cx, a, p)
    if of_library(callee):
        read_as_base(cx, given)
    taken: list[tuple[Type | None, Mode]] = [(p.type, p.mode) for p in params]
    (typed_arguments if of_library(callee) else strict_arguments)(cx, e, taken, what)
    note_bare(cx, callee, params, given)
    return called_result(cx, e, callee)


def distinct_new(cx: FnCtxt, e: ast.Call, name: str) -> Type:
    callee = cx.funcs[f"{name}{QUALIFIER}{MAKE}"]
    e.func = loaded(callee.name, e.func)
    return call_named(cx, e, callee.name)
