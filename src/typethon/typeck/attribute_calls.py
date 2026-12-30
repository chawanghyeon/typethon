import ast
from collections.abc import Callable

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, CompileError, Fix, error_at, help_only, replaced, span_of
from typethon.middle.intrinsic import Intrinsic
from typethon.middle.near_names import near_fix
from typethon.middle.program import Func, Var
from typethon.middle.types import (
    BYTES,
    JSONV,
    NONE,
    STR,
    AsyncIterT,
    BoxFnT,
    ClassT,
    DictT,
    DynT,
    EnumT,
    IterT,
    ListT,
    Mode,
    NamedT,
    OptT,
    Prim,
    SetT,
    TaskT,
    Type,
    VarTupleT,
    class_name,
    item_type,
    present,
    set_type,
    show,
)
from typethon.syntax.astutil import placed, source_text
from typethon.syntax.expressions import named
from typethon.syntax.new_nodes import part_of
from typethon.syntax.rebinding import last_used
from typethon.typeck.any_lending import lent_any
from typethon.typeck.any_paths import any_call
from typethon.typeck.arguments import no_keywords, rewritten_call, typed_arguments
from typethon.typeck.awaits import async_iter_call, task_call
from typethon.typeck.byte_methods import BYTES_METHODS, bytes_method, bytes_static
from typethon.typeck.copying import check_shallow_copy, copied, require_own_items, require_owned_copy
from typethon.typeck.distinct import distinct_method, distinct_of
from typethon.typeck.enum_calls import lifted_method
from typethon.typeck.exception_values import native_method, reads_tested
from typethon.typeck.files import bfile_method, file_method
from typethon.typeck.function_values import call_field
from typethon.typeck.generic_constructors import static_copy
from typethon.typeck.lineage import lineage, method_named, stored_function
from typethon.typeck.method_calls import base_type, invoke_static, receive, user_method
from typethon.typeck.methods import (
    KEYWORD_METHODS,
    METHOD_OWNERS,
    TUPLE_METHODS,
    dict_method,
    first_owned,
    list_method,
    set_items,
    set_method,
)
from typethon.typeck.missing_members import field_lost, missing_method, near_member
from typethon.typeck.native_calls import library_method, library_static, module_call, module_path
from typethon.typeck.none_asserts import held_help
from typethon.typeck.number_methods import float_method, float_static, int_method, int_static
from typethon.typeck.open_fields import learn_added
from typethon.typeck.open_objects import is_open
from typethon.typeck.open_steps import call_open
from typethon.typeck.open_types import fill, fill_list, partial_kind
from typethon.typeck.other_defaults import get_or_other
from typethon.typeck.overridden_generators import overridden_generator
from typethon.typeck.places import require_value, static_owner
from typethon.typeck.record_methods import RECORD_METHODS, record_method
from typethon.typeck.reductions import keyed_call
from typethon.typeck.state import FnCtxt
from typethon.typeck.tables import as_table
from typethon.typeck.templates import template_call
from typethon.typeck.text_methods import str_method
from typethon.typeck.translations import str_static, translated
from typethon.typeck.typed_dict_calls import typed_method
from typethon.typeck.typed_reads import converted_here, require_key, set_first, typed_or_converted
from typethon.typeck.union_members import by_member
from typethon.typeck.variants import variant

ASYNC_ITERATOR_METHODS = ("aclose", "asend", "athrow")
GENERATOR_METHODS = ("send", "throw", "close")
METHODS: dict[str, Callable[..., Type]] = {
    "list": list_method,
    "str": str_method,
    "int": int_method,
    "float": float_method,
    "dict": dict_method,
    "set": set_method,
    "file": file_method,
    "bfile": bfile_method,
    "bytes": bytes_method,
}


def method_owner(t: Type) -> str:
    kinds = {"dict": DictT, "list": ListT, "set": SetT}
    return next((kind for kind, held in kinds.items() if isinstance(t, held)), t.name if isinstance(t, Prim) else "")


def call_attribute(cx: FnCtxt, e: ast.Call, f: ast.Attribute) -> Type:
    path = module_path(cx, f)
    if path is not None:
        return module_call(cx, e, f, path)
    if named(f.value, MODULE_CALLS) and cx.bindings.key(f.value) not in cx.current().vars:
        return MODULE_CALLS[f.value.id](cx, e, f)
    if e in cx.keyed:
        return keyed_call(cx, e, "sort")
    given = given_first(cx, e, f)
    found = class_call(cx, e, f) if given is None else None
    if found is not None:
        return found
    t = bound_call(cx, e, given or f)
    if cx.calls.get(e) is not Intrinsic.CALL:
        cx.receivers.add(e)
    return t


def class_call(cx: FnCtxt, e: ast.Call, f: ast.Attribute) -> Type | None:
    made = library_static(cx, e, f)
    if made is not None:
        return made
    static = static_method(cx, f)
    if static is None:
        return None
    return invoke_static(cx, e, f, variant(cx, e, static_copy(cx, e, f, static)))


def closed_by_hand(cx: FnCtxt, e: ast.Call, name: ast.Name) -> CompileError:
    text, source, at = source_text(name), cx.errors.text_at(e), span_of(e)
    fix = help_only(f"write `del {text}` after its last use, in the function that made the generator")
    if source and last_used(source, (at.line, at.col), text):
        fix = Fix(f"write `del {text}`", Applicability.UNSAFE, (replaced(e, f"del {text}"),))
    return error_at(e, Code.INVALID_GENERATOR, "a generator closes when its variable ends or is deleted", fix)


def generator_method(cx: FnCtxt, e: ast.Call, f: ast.Attribute) -> CompileError:
    if f.attr == "close" and isinstance(f.value, ast.Name):
        return closed_by_hand(cx, e, f.value)
    return error_at(
        f,
        Code.INVALID_GENERATOR,
        f"`{f.attr}` of a generator is not supported; `for`, `next` and `yield from` read it",
        help_only("give the generator what it needs as a parameter"),
    )


def special_receiver(cx: FnCtxt, e: ast.Call, f: ast.Attribute, recv: Type) -> Type | None:
    if isinstance(recv, TaskT):
        return task_call(cx, e, f, recv)
    if isinstance(recv, AsyncIterT):
        return async_iter_call(cx, e, f, recv)
    if isinstance(recv, IterT):
        raise generator_method(cx, e, f)
    if stored_function(cx, recv, f.attr):
        return call_field(cx, e, f)
    if isinstance(recv, NamedT) and f.attr in RECORD_METHODS:
        return record_method(cx, e, f, recv)
    if isinstance(recv, EnumT | NamedT):
        return lifted_method(cx, e, f, recv)
    kind = distinct_of(cx, recv)
    return None if kind is None else distinct_method(cx, e, f, recv, kind)


def fill_update(cx: FnCtxt, e: ast.Call, f: ast.Attribute, name: str) -> Type:
    given = first_owned(cx, e)
    if not isinstance(given, DictT):
        raise error_at(e.args[0], Code.INVALID_ARGUMENT_TYPE, f"`update` takes a dict, got {show(given)}")
    fill(cx, name, given)
    return bound_call(cx, e, f)


def fill_joined(cx: FnCtxt, e: ast.Call, f: ast.Attribute, name: str) -> Type:
    t = set_items(cx, e.args[0], None)
    item = JSONV if t == JSONV else item_type(t)
    if item is None:
        raise error_at(e.args[0], Code.INVALID_ARGUMENT_TYPE, f"`update` takes the items to add, got {show(t)}")
    fill(cx, name, set_type(item, e.args[0], set_first(cx, e.args[0], item)))
    return bound_call(cx, e, f)


def fill_partial(cx: FnCtxt, e: ast.Call, f: ast.Attribute) -> Type | None:
    partial = partial_kind(cx, f.value, ast.List)
    if partial is not None and f.attr == "append":
        no_keywords(e)
        cx.calls[e] = Intrinsic.APPEND
        return fill_list(cx, e, f, partial)
    filling = partial_kind(cx, f.value, ast.Dict)
    if filling is not None and f.attr == "update" and len(e.args) == 1 and not e.keywords:
        return fill_update(cx, e, f, filling)
    started = partial_kind(cx, f.value, ast.Call)
    if started is not None and f.attr == "update" and e.args and not e.keywords:
        return fill_joined(cx, e, f, started)
    if started is None or f.attr != "add":
        return None
    no_keywords(e)
    cx.calls[e] = Intrinsic.SET_ADD
    (item,) = typed_arguments(cx, e, [(None, Mode.OWN)], "`add`")
    require_key(cx, e.args[0], item, place=e)
    fill(cx, started, set_type(item, e.args[0]))
    cx.enter.expr(cx, f.value, None, Mode.INOUT)
    return NONE


def called_object(cx: FnCtxt, e: ast.Call, held: ast.expr) -> Type:
    f = placed(ast.Attribute(held, "__call__", ast.Load()), held)
    e.func = f
    return call_attribute(cx, e, f)


def field_object(cx: FnCtxt, e: ast.Call, f: ast.Attribute, recv: Type) -> Type | None:
    held = present(cx.classes[class_name(recv)].fields.get(f.attr)) if class_name(recv) in cx.classes else None
    if held is None or method_named(cx, recv, f.attr) is not None or method_named(cx, held, "__call__") is None:
        return None
    return called_object(cx, e, f)


def called_property(cx: FnCtxt, e: ast.Call, f: ast.Attribute) -> Type:
    held = present(cx.enter.expr(cx, f, None, Mode.READ))
    if isinstance(held, BoxFnT) and f.attr in cx.module.attributes:
        raise error_at(
            e,
            Code.INVALID_CALL,
            f"`{f.attr}` is a function in the class body, which CPython calls with the object as its first argument",
            help_only("define it with `def` in the class"),
        )
    if isinstance(held, BoxFnT):
        return call_field(cx, e, f)
    if held is not None and method_named(cx, held, "__call__") is not None:
        return called_object(cx, e, f)
    fix = Fix("read it without `()`", Applicability.UNSAFE, (replaced(e, source_text(f)),))
    raise error_at(e, Code.INVALID_CALL, f"`{f.attr}` is a property", fix)


def called_member(cx: FnCtxt, e: ast.Call, f: ast.Attribute, callee: Func, recv: Type) -> Type:
    if callee.decorator == "property":
        return called_property(cx, e, f)
    require_own_items(cx, e, f, recv)
    if isinstance(recv, DynT) and callee.generator and (made := overridden_generator(cx, e, f, callee, recv)):
        return made
    return user_method(cx, e, f, variant(cx, e, callee), recv)


def by_its_value(cx: FnCtxt, t: Type, method: str) -> bool:
    if not isinstance(t, EnumT) or not cx.enums[t.name].mixin:
        return False
    tools, owner = cx.enums[t.name].tools, method_owner(cx.enums[t.name].value_type())
    return method in METHOD_OWNERS.get(owner, ()) and method not in {*tools.methods, *tools.statics}


def bound_call(cx: FnCtxt, e: ast.Call, f: ast.Attribute) -> Type:
    learn_added(cx, e, f)
    filled = fill_partial(cx, e, f)
    if filled is not None:
        return filled
    if f.attr in (*ASYNC_ITERATOR_METHODS, *GENERATOR_METHODS):
        cx.pinned.add(f.value)
    reads_tested(cx, f)
    recv = base_type(cx, f.value)
    if is_open(recv):
        return call_open(cx, e, recv)
    if by_its_value(cx, recv, f.attr):
        f.value = part_of(f.value, "value", f.value)
        recv = base_type(cx, f.value)
    made = typed_method(cx, e, f, recv) or template_call(cx, e, f, recv) or translated(cx, e, f, recv)
    made = made or get_or_other(cx, e, f, recv)
    made = made or special_receiver(cx, e, f, recv)
    made = made or field_object(cx, e, f, recv) or any_call(cx, e, f, recv) or by_member(cx, e, f.value, recv, Mode.OWN)
    if made is not None:
        return made
    callee = method_named(cx, recv, f.attr)
    typed = library_method(cx, e, f.attr, recv, callee)
    if typed is not None:
        return typed
    if callee is not None:
        return called_member(cx, e, f, callee, recv)
    if isinstance(recv, ClassT) and recv.rules.reads_as and f.attr in BYTES_METHODS:
        f.value, recv = part_of(f.value, recv.rules.reads_as, f.value), BYTES
        cx.enter.expr(cx, f.value, None, Mode.READ)
    t = builtin_method(cx, e, f, recv)
    if e not in cx.calls:
        cx.calls[e] = Intrinsic(f.attr)
    return t


def takes_names(recv: Type, method: str) -> bool:
    return (isinstance(recv, DictT) and method == "update") or (recv == BYTES and method == "hex")


def takes_keywords(e: ast.Call, name: str, recv: Type) -> None:
    if name not in KEYWORD_METHODS and not takes_names(recv, name):
        no_keywords(e)


def member_named(cx: FnCtxt, f: ast.Attribute) -> tuple[str | None, Var | None, Func | None]:
    owner, var = static_owner(cx, f.value)
    return owner, var, cx.funcs.get(f"{owner}.{f.attr}")


def given_first(cx: FnCtxt, e: ast.Call, f: ast.Attribute) -> ast.Attribute | None:
    owner, var, callee = member_named(cx, f)
    if owner is None or var is not None or callee is None or not callee.receiver or not e.args:
        return None
    if isinstance(e.args[0], ast.Starred) or callee.decorator in ("property", "setter"):
        return None
    taken = base_type(cx, e.args[0])
    if not isinstance(taken, ClassT | DynT) or owner not in lineage(cx, taken.name):
        return None
    cx.named_methods[f] = (owner, f.attr, taken.name)
    first, *e.args = e.args
    e.func = part_of(first, f.attr, f)
    return e.func


def static_method(cx: FnCtxt, f: ast.Attribute) -> Func | None:
    owner, var, callee = member_named(cx, f)
    if callee is None and var is None and owner is not None:
        advice = near_member(cx, f, owner)
        raise error_at(f, Code.UNRESOLVED_ATTRIBUTE, f"`{owner}` has no method `{f.attr}`", advice)
    if callee is not None and var is None and callee.receiver:
        raise error_at(
            f, Code.INVALID_CALL, f"`{owner}.{f.attr}` is not a static method", help_only("call it on an instance")
        )
    return callee if callee is not None and not callee.receiver else None


def builtin_method(cx: FnCtxt, e: ast.Call, f: ast.Attribute, recv: Type) -> Type:
    name = f.attr
    native = native_method(cx, e, f, name, recv)
    if native is not None:
        return native
    if isinstance(recv, VarTupleT) and name not in TUPLE_METHODS:
        raise error_at(
            f,
            Code.UNRESOLVED_ATTRIBUTE,
            f"a tuple has no method `{name}`, as it cannot be changed",
            help_only(f"annotate list[{show(recv.elem)}] to change it in place, or build a new tuple"),
        )
    owner = method_owner(recv)
    if owner in ("file", "bfile", "bytes") or name in METHOD_OWNERS.get(owner, ()):
        takes_keywords(e, name, recv)
        return METHODS[owner](cx, e, f, name, recv)
    if name == "copy":
        no_keywords(e)
        receive(cx, f.value, recv, Mode.READ)
        require_owned_copy(cx, f, e, f.value, recv)
        whole = None if e.args or e.keywords else lent_any(cx, f.value, recv)
        if isinstance(whole, ast.Call):
            return rewritten_call(cx, e, whole)
        check_shallow_copy(cx, e, f, recv)
        typed_arguments(cx, e, [], "`copy`")
        return recv
    owners = [kind for kind, names in METHOD_OWNERS.items() if name in names]
    if name == "decode" and recv == STR:
        advice = help_only('open the file with `open(path, "rb")` to read bytes')
        raise error_at(f, Code.UNRESOLVED_ATTRIBUTE, "a str has no method `decode`, which reads bytes", advice)
    if not owners:
        if isinstance(recv, OptT):
            require_value(cx, recv, f.value, f.value)
        if name in cx.errors.members or field_lost(cx, recv, name):
            raise CompileError()
        raise error_at(f, Code.UNRESOLVED_ATTRIBUTE, f"unknown method `{name}`", near_method(cx, f, recv, owner))
    raise error_at(
        f,
        Code.UNRESOLVED_ATTRIBUTE,
        f"`{name}` needs a {' or '.join(owners)}, got {show(recv)}",
        method_help(cx, f, recv, owners),
    )


def near_method(cx: FnCtxt, f: ast.Attribute, recv: Type, owner: str) -> Fix | None:
    return missing_method(cx, recv, f) or near_fix(cx.errors, f, f.attr, METHOD_OWNERS.get(owner, ()))


def method_help(cx: FnCtxt, f: ast.Attribute, recv: Type, owners: list[str]) -> Fix | None:
    if recv == JSONV:
        return any_method_help(cx, f, owners)
    found = held_help(cx, f.value, recv) or as_table(cx, f.value, recv)
    if owners != ["str"] or present(recv) != JSONV or (found is not None and found.edits):
        return found
    return converted_here(cx, f.value, STR) or found


def any_method_help(cx: FnCtxt, f: ast.Attribute, owners: list[str]) -> Fix | None:
    read = source_text(f.value)
    if owners == ["str"]:
        return typed_or_converted(cx, f.value, STR)
    if "list" not in owners:
        return None
    return help_only(f"put it in a typed list, change that and store it back: `{read} = items`")


MODULE_CALLS: dict[str, Callable[[FnCtxt, ast.Call, ast.Attribute], Type]] = {
    "copy": copied,
    "bytes": bytes_static,
    "int": int_static,
    "float": float_static,
    "str": str_static,
}
