import ast
from collections.abc import Callable

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.lowering.builtin_lowering import KEYS
from typethon.middle.contracts import contract_passed
from typethon.middle.intrinsic import Intrinsic
from typethon.middle.natives import PREFIX
from typethon.middle.types import AsyncIterT, CoroT, FrozenSetT, Mode, SetT, Type, UnionT, show, sized
from typethon.syntax.annotation_parts import generic_name
from typethon.syntax.astutil import placed
from typethon.syntax.calls import calls_hidden, empty_set
from typethon.syntax.contracts import CONTRACTS
from typethon.typeck.arguments import arity, no_keywords
from typethon.typeck.attribute_calls import call_attribute, called_object
from typethon.typeck.builtin_calls import args_as_text, pow_mod, typed_builtin
from typethon.typeck.exception_groups import GROUP_STEPS, group_step
from typethon.typeck.files import SPECIAL_CALLS, input_line, open_file, std_stream
from typethon.typeck.filled_fields import empties_fix
from typethon.typeck.function_values import call_expression, local_call
from typethon.typeck.generic_constructors import construct_generic, generic_called
from typethon.typeck.instance_tests import callable_call, instance_call
from typethon.typeck.instances import class_instance, require_concrete
from typethon.typeck.iteration import ended_value, iterated, next_item, throw_item, unlisted
from typethon.typeck.lineage import method_named
from typethon.typeck.methods import frozenset_of, key_set, set_of, tuple_of
from typethon.typeck.named_attributes import named_attribute
from typethon.typeck.named_calls import call_named, named_value
from typethon.typeck.narrowing import held_members
from typethon.typeck.native_calls import library_call, native_call
from typethon.typeck.open_objects import is_open
from typethon.typeck.open_steps import call_open
from typethon.typeck.places import variable_place
from typethon.typeck.range_lengths import range_length
from typethon.typeck.reductions import DEFAULTED, extreme, keyed_call, reduce_call
from typethon.typeck.state import FnCtxt
from typethon.typeck.turned_rows import columns, turns_rows
from typethon.typeck.union_members import by_member
from typethon.typeck.variables import (
    is_field_parameter,
    is_type_call,
    known_missing,
    names_value,
    not_type_var,
    require_known,
    undefined_name,
    unshown_class,
    variable,
)
from typethon.validate.builtin_names import BUILTINS

LOOP_BUILTINS = {"range", "enumerate", "zip", "reversed"}
REDUCERS = {"sorted", "sum", "any", "all"}
COLLECTING: dict[str, Callable[[FnCtxt, ast.Call], Type]] = {
    "set": set_of,
    "frozenset": frozenset_of,
    "tuple": tuple_of,
    KEYS: key_set,
}


def typed_call(cx: FnCtxt, e: ast.Call) -> Type:
    if isinstance(e.func, ast.Name):
        require_known(cx, e.func)
        t = local_call(cx, e, e.func.id)
        return call_name(cx, e, e.func.id) if t is None else t
    if isinstance(e.func, ast.Attribute):
        return call_attribute(cx, e, e.func)
    if isinstance(e.func, ast.Subscript) and generic_name(e.func) in cx.generic_classes:
        return call_named(cx, e, class_instance(cx, e.func).name)
    if isinstance(e.func, ast.Call | ast.Subscript):
        made = call_expression(cx, e)
        return called_object(cx, e, e.func) if made is None else made
    raise error_at(e, Code.UNSUPPORTED_SYNTAX, "unsupported call")


def call_name(cx: FnCtxt, e: ast.Call, name: str) -> Type:
    assert isinstance(e.func, ast.Name)
    not_type_var(cx, e.func)
    hidden = name in BUILTINS and is_field_parameter(name, cx.current(), cx.classes)
    held = variable(cx, e.func)[1]
    if held is not None and not hidden:
        return call_object(cx, e, e.func, held.type)
    if name in cx.funcs or name in cx.classes or name in cx.record_nodes:
        return call_named(cx, e, name)
    if names_value(cx, name):
        return named_value(cx, e, name)
    known_missing(cx, name)
    if e in cx.keyed or name in COLLECTING:
        return keyed_call(cx, e, name) if e in cx.keyed else COLLECTING[name](cx, e)
    if name in SPECIAL_CALLS:
        return special_call(cx, e, name)
    return builtin_call(cx, e, name) if name in BUILTINS else imported_call(cx, e, e.func)


def imported_call(cx: FnCtxt, e: ast.Call, called: ast.Name) -> Type:
    known_missing(cx, called.id)
    made = library_call(cx, e, called.id)
    if made is not None:
        return made
    if is_type_call(cx, e):
        raise unshown_class(e)
    if called.id in CONTRACTS:
        raise contract_passed(cx.errors, called)
    found = named_attribute(cx, e)
    if found is not None:
        return found
    raise undefined_name(cx, called)


def call_object(cx: FnCtxt, e: ast.Call, held: ast.Name, t: Type) -> Type:
    if is_open(t):
        return call_open(cx, e, t)
    if method_named(cx, t, "__call__") is None:
        raise error_at(held, Code.INVALID_CALL, f"`{held.id}` is not a function")
    return called_object(cx, e, held)


def builtin_call(cx: FnCtxt, e: ast.Call, name: str) -> Type:
    if name in LOOP_BUILTINS:
        if turns_rows(e):
            return columns(cx, e)
        raise unlisted(e, f"{name}(...) can only be used in a for loop")
    if name in SPECIAL_BUILTINS:
        return SPECIAL_BUILTINS[name](cx, e)
    name = args_as_text(cx, e, name)
    cx.calls[e] = Intrinsic(name)
    if name in DEFAULTED and len(e.args) == 1:
        return extreme(cx, e, name)
    if name not in ("sorted", "print"):
        no_keywords(e)
    if name in REDUCERS:
        return reduce_call(cx, e, name)
    counted = range_length(cx, e) if name == "len" else None
    return counted or size_by_member(cx, e, name) or typed_builtin(cx, e, name)


def size_by_member(cx: FnCtxt, e: ast.Call, name: str) -> Type | None:
    t = variable_place(cx, e.args[0]) if name == "len" and len(e.args) == 1 else None
    if not isinstance(t, UnionT) or not all(map(sized, held_members(cx, e.args[0], t))):
        return None
    return by_member(cx, e, e.args[0], t, Mode.READ)


def special_call(cx: FnCtxt, e: ast.Call, name: str) -> Type:
    if name in GROUP_STEPS:
        return group_step(cx, e, name)
    if name == "open":
        return open_file(cx, e)
    if name == "input":
        return input_line(cx, e)
    if name == "$throw":
        return throw_item(cx, e)
    if name in ("$returned", "$stopped"):
        return ended_value(cx, e, name == "$stopped")
    return std_stream(cx, e)


def anext_call(cx: FnCtxt, e: ast.Call) -> Type:
    no_keywords(e)
    arity(e, e.args, 1, "`anext`")
    source = e.args[0]
    if not isinstance(source, ast.Name):
        raise error_at(
            source,
            Code.INVALID_ASYNC,
            "`anext` takes the variable that holds an async iterator",
            help_only("assign the async generator call to a variable first"),
        )
    t = iterated(cx, source)
    if isinstance(t, AsyncIterT):
        cx.calls[e] = Intrinsic.ANEXT
        return CoroT("$future_anext", t.item, (t,), native="Aanext", framed=True)
    if method_named(cx, t, "__anext__") is None:
        raise error_at(source, Code.INVALID_ARGUMENT_TYPE, f"`anext` takes an async iterator, got {show(t)}")
    f = placed(ast.Attribute(source, "__anext__", ast.Load()), source)
    e.func, e.args = f, []
    return call_attribute(cx, e, f)


def infer_Call(cx: FnCtxt, e: ast.Call, expected: Type | None, use: Mode) -> Type:
    if empty_set(e):
        assert isinstance(e.func, ast.Name)
        if not isinstance(expected, SetT):
            raise error_at(
                e,
                Code.MISSING_ANNOTATION,
                f"cannot infer the type of `{e.func.id}()`",
                empties_fix(cx, e) or help_only(f"annotate it like `s: {e.func.id}[int] = {e.func.id}()`"),
            )
        t = (FrozenSetT if e.func.id == "frozenset" else SetT)(expected.elem)
        cx.calls[e] = t
        return t
    if calls_hidden(e, PREFIX):
        return native_call(cx, e, expected)
    cx.hints[e] = expected
    require_concrete(cx, e)
    if use is Mode.READ:
        cx.only_read.add(e)
    template = generic_called(cx, e)
    return typed_call(cx, e) if template is None else construct_generic(cx, e, template, expected)


SPECIAL_BUILTINS: dict[str, Callable[[FnCtxt, ast.Call], Type]] = {
    "isinstance": instance_call,
    "callable": callable_call,
    "next": next_item,
    "anext": anext_call,
    "pow": pow_mod,
}
