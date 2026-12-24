import ast
from collections.abc import Callable, Iterable

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, Fix, error_at, help_only, import_fix, replaced
from typethon.middle.library import MAKE, QUALIFIER
from typethon.middle.natives import PREFIX
from typethon.middle.program import Func, Intrinsic, Param, Rewrite, field_params
from typethon.middle.special import reached_types, runs_user_code
from typethon.middle.types import (
    BFILE,
    BYTES,
    COPY_RAISES,
    FILE,
    JSONV,
    NONE,
    PRIMS,
    STR,
    AsyncIterT,
    ClassT,
    CoroT,
    DictT,
    EnumT,
    FrozenSetT,
    ListT,
    Mode,
    NamedT,
    NewT,
    OptT,
    Prim,
    SetT,
    TaskT,
    Type,
    VarTupleT,
    copy_call,
    is_copy,
    member_help,
    set_type,
    shared_items,
    show,
)
from typethon.syntax.astutil import (
    calls_hidden,
    empty_set,
    generic_name,
    loaded,
    named,
    placed,
    source_text,
    takes_slice,
)
from typethon.typeck.annotations import named_type, record_type
from typethon.typeck.any_conversions import freeze
from typethon.typeck.arguments import (
    arity,
    bind_arguments,
    bind_call,
    called_result,
    no_keywords,
    passed_mode,
    typed_arguments,
)
from typethon.typeck.assignments import copy_borrowed
from typethon.typeck.awaits import async_iter_call, task_call
from typethon.typeck.builtin_calls import args_as_text, pow_mod, typed_builtin
from typethon.typeck.byte_methods import bytes_method, bytes_static
from typethon.typeck.distinct import distinct_method, distinct_of
from typethon.typeck.enum_calls import enum_method
from typethon.typeck.exception_values import native_method, new_exception
from typethon.typeck.files import SPECIAL_CALLS, bfile_method, file_method, input_line, open_file, std_stream
from typethon.typeck.function_values import call_expression, call_field, local_call
from typethon.typeck.generics import call_generic, given_arguments, lent_argument
from typethon.typeck.inferred_params import learn_arguments
from typethon.typeck.instance_tests import callable_call, instance_call
from typethon.typeck.instances import class_instance, instance_named, instance_of, require_concrete, unify_type
from typethon.typeck.iteration import iterated, next_item, throw_item, unlisted
from typethon.typeck.lineage import generic_in, method_named, stored_function
from typethon.typeck.method_calls import base_type, invoke_static, operator_call, receive, rewrite_as, user_method
from typethon.typeck.methods import (
    KEYWORD_METHODS,
    METHOD_OWNERS,
    TUPLE_METHODS,
    dict_method,
    first_owned,
    frozenset_of,
    list_method,
    set_method,
    set_of,
    tuple_of,
)
from typethon.typeck.narrowing import kill_paths, path_key
from typethon.typeck.native_calls import (
    library_call,
    library_method,
    library_static,
    module_call,
    module_path,
    native_call,
    prepare_arguments,
)
from typethon.typeck.number_methods import float_method, float_static, int_method, int_static
from typethon.typeck.open_types import fill, fill_list, partial_kind
from typethon.typeck.places import require_value, static_owner
from typethon.typeck.record_methods import RECORD_METHODS, record_method
from typethon.typeck.reductions import DEFAULTED, extreme, keyed_call, reduce_call
from typethon.typeck.state import FnCtxt
from typethon.typeck.tables import as_table
from typethon.typeck.text_methods import str_method, str_static
from typethon.typeck.typed_dict_calls import typed_method
from typethon.typeck.variables import (
    is_field_parameter,
    is_type_call,
    names_exception,
    names_value,
    not_type_var,
    require_known,
)
from typethon.typeck.variants import variant
from typethon.validate.builtin_names import BUILTINS, undefined

ASYNC_ITERATOR_METHODS = ("aclose", "asend", "athrow")
LOOP_BUILTINS = {"range", "enumerate", "zip", "reversed"}
REDUCERS = {"sorted", "sum", "any", "all"}
COLLECTING: dict[str, Callable[[FnCtxt, ast.Call], Type]] = {
    "set": set_of,
    "frozenset": frozenset_of,
    "tuple": tuple_of,
}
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


def qualified_name(callee: Func) -> str:
    name = callee.node.name
    return f"{callee.owner}.{name}" if callee.owner else name


def method_owner(t: Type) -> str:
    kinds = {"dict": DictT, "list": ListT, "set": SetT}
    return next((kind for kind, held in kinds.items() if isinstance(t, held)), t.name if isinstance(t, Prim) else "")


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
        return call_expression(cx, e)
    raise error_at(e, Code.UNSUPPORTED_SYNTAX, "unsupported call")


def call_name(cx: FnCtxt, e: ast.Call, name: str) -> Type:
    assert isinstance(e.func, ast.Name)
    not_type_var(cx, e.func)
    hidden = name in BUILTINS and is_field_parameter(name, cx.current(), cx.classes)
    if name in cx.current().vars and not hidden:
        return call_object(cx, e, e.func)
    if name in cx.funcs or name in cx.classes or name in cx.record_nodes:
        return call_named(cx, e, name)
    if names_value(cx, name):
        return named_value(cx, e, name)
    if e in cx.keyed or name in COLLECTING:
        return keyed_call(cx, e, name) if e in cx.keyed else COLLECTING[name](cx, e)
    if name in SPECIAL_CALLS:
        return special_call(cx, e, name)
    return builtin_call(cx, e, name) if name in BUILTINS else imported_call(cx, e, e.func)


def imported_call(cx: FnCtxt, e: ast.Call, called: ast.Name) -> Type:
    made = library_call(cx, e, called.id)
    if made is not None:
        return made
    if is_type_call(cx, e):
        raise error_at(
            e,
            Code.INVALID_CALL,
            "`type(x)` is only supported as `type(x).__name__`",
            help_only("compare `type(x).__name__` with a name, or test a class with `isinstance(x, C)`"),
        )
    raise undefined(called, called.id, Code.UNRESOLVED_REFERENCE, f"`{called.id}` is not defined")


def call_object(cx: FnCtxt, e: ast.Call, held: ast.Name) -> Type:
    if method_named(cx, cx.current().vars[held.id].type, "__call__") is None:
        raise error_at(held, Code.INVALID_CALL, f"`{held.id}` is not a function")
    f = placed(ast.Attribute(held, "__call__", ast.Load()), held)
    e.func = f
    return call_attribute(cx, e, f)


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
    typed_arguments(
        cx, e, [(cx.enums[name].value_type() if isinstance(t, EnumT) else PRIMS[t.name], Mode.READ)], f"`{name}`"
    )
    cx.calls[e] = t if isinstance(t, EnumT) else Intrinsic(t.name)
    return t


def call_named(cx: FnCtxt, e: ast.Call, name: str) -> Type:
    callee = cx.funcs.get(name) or (None if e in cx.assembled else cx.funcs.get(f"{name}.__init__"))
    if e in cx.only_read and (callee is None or callee.name == f"{name}.__init__"):
        copy_borrowed(cx, e, callee)
    if callee is not None:
        callee = variant(cx, e, callee)
        return invoke(cx, e, callee, callee.params, f"`{name}`")
    return construct(cx, e, name)


def construct(cx: FnCtxt, e: ast.Call, name: str) -> Type:
    if name in cx.record_nodes:
        t = record_type(cx, name)
        bind_arguments(cx, e, list(zip(t.names, cx.record_defaults[name], strict=True)), f"`{name}`")
        typed_arguments(cx, e, [(ft, Mode.OWN) for ft in t.elems], f"`{name}`")
        cx.calls[e] = t
        return t
    if e in cx.assembled:
        kill_paths(cx, {path_key(cx, a) for a in e.args}, set())
        fields = cx.classes[name].fields
        for field, a in zip(cx.constructed[name], e.args, strict=True):
            fields.setdefault(field, cx.enter.expr(cx, a, None, Mode.OWN))
    else:
        cls = cx.classes[name]
        bind_arguments(cx, e, [(field, cls.defaults.get(field)) for field in cls.fields], f"`{name}`")
        typed_arguments(cx, e, [(t, Mode.OWN) for t in cls.fields.values()], f"`{name}`")
    return new_object(cx, e, name)


def new_object(cx: FnCtxt, e: ast.Call, name: str) -> Type:
    made = cx.libraries.object_type(name)
    cx.calls[e] = made
    return made


def builtin_call(cx: FnCtxt, e: ast.Call, name: str) -> Type:
    if name in LOOP_BUILTINS:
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
    return typed_builtin(cx, e, name)


def call_attribute(cx: FnCtxt, e: ast.Call, f: ast.Attribute) -> Type:
    path = module_path(cx, f)
    if path is not None:
        return module_call(cx, e, f, path)
    if named(f.value, MODULE_CALLS) and cx.bindings.key(f.value) not in cx.current().vars:
        return MODULE_CALLS[f.value.id](cx, e, f)
    if e in cx.keyed:
        return keyed_call(cx, e, "sort")
    found = class_call(cx, e, f)
    if found is not None:
        return found
    t = bound_call(cx, e, f)
    if cx.calls.get(e) is not Intrinsic.CALL:
        cx.receivers.add(e)
    return t


def class_call(cx: FnCtxt, e: ast.Call, f: ast.Attribute) -> Type | None:
    made = library_static(cx, e, f)
    if made is not None:
        return made
    static = static_method(cx, f)
    return None if static is None else invoke_static(cx, e, f, static)


def special_receiver(cx: FnCtxt, e: ast.Call, f: ast.Attribute, recv: Type) -> Type | None:
    if isinstance(recv, TaskT):
        return task_call(cx, e, f, recv)
    if isinstance(recv, AsyncIterT):
        return async_iter_call(cx, e, f, recv)
    if stored_function(cx, recv, f.attr):
        return call_field(cx, e, f)
    if isinstance(recv, EnumT):
        return enum_method(cx, e, f, recv)
    if isinstance(recv, NamedT) and f.attr in RECORD_METHODS:
        return record_method(cx, e, f, recv)
    kind = distinct_of(cx, recv)
    return None if kind is None else distinct_method(cx, e, f, recv, kind)


def fill_update(cx: FnCtxt, e: ast.Call, f: ast.Attribute, name: str) -> Type:
    given = first_owned(cx, e)
    if not isinstance(given, DictT):
        raise error_at(e.args[0], Code.INVALID_ARGUMENT_TYPE, f"`update` takes a dict, got {show(given)}")
    fill(cx, name, given)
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
    if started is None or f.attr != "add":
        return None
    no_keywords(e)
    cx.calls[e] = Intrinsic.SET_ADD
    (item,) = typed_arguments(cx, e, [(None, Mode.OWN)], "`add`")
    fill(cx, started, set_type(item, e.args[0]))
    cx.enter.expr(cx, f.value, None, Mode.INOUT)
    return NONE


def bound_call(cx: FnCtxt, e: ast.Call, f: ast.Attribute) -> Type:
    filled = fill_partial(cx, e, f)
    if filled is not None:
        return filled
    if f.attr in ASYNC_ITERATOR_METHODS:
        cx.pinned.add(f.value)
    recv = base_type(cx, f.value)
    made = typed_method(cx, e, f, recv) or special_receiver(cx, e, f, recv)
    if made is not None:
        return made
    callee = method_named(cx, recv, f.attr)
    typed = library_method(cx, e, f.attr, recv, callee)
    if typed is not None:
        return typed
    if callee is not None and callee.decorator == "property":
        raise error_at(
            e,
            Code.INVALID_CALL,
            f"`{f.attr}` is a property",
            Fix("read it without `()`", Applicability.UNSAFE, (replaced(e, source_text(f)),)),
        )
    if callee is not None:
        return user_method(cx, e, f, variant(cx, e, callee), recv)
    if f.attr not in KEYWORD_METHODS and not takes_names(recv, f.attr):
        no_keywords(e)
    t = builtin_method(cx, e, f, recv)
    if e not in cx.calls:
        cx.calls[e] = Intrinsic(f.attr)
    return t


def deepcopy(cx: FnCtxt, e: ast.Call, f: ast.Attribute) -> Type:
    if not cx.copy_module:
        raise error_at(f, Code.MISSING_IMPORT, f"`copy.{f.attr}` is used without `import copy`", import_fix("copy"))
    if f.attr != "deepcopy":
        raise error_at(
            f,
            Code.UNRESOLVED_IMPORT,
            f"`copy.{f.attr}` is not supported",
            Fix("use `copy.deepcopy`", Applicability.UNSAFE, (replaced(f, "copy.deepcopy"),)),
        )
    freeze_slices(cx, e.args)
    (t,) = typed_arguments(cx, e, [(None, Mode.READ)], "`copy.deepcopy`")
    require_owned_copy(cx, e, e, e.args[0], t)
    require_copied_whole(cx, e, t)
    if t == JSONV:
        return rewrite_as(cx, e, Rewrite(operator_call(cx, e, "own_copy", [e.args[0]], t)[0]))
    cx.calls[e] = Intrinsic.DEEPCOPY
    return t


def freeze_slices(cx: FnCtxt, values: Iterable[ast.expr]) -> None:
    for value in values:
        if isinstance(value, ast.IfExp):
            freeze_slices(cx, (value.body, value.orelse))
        elif takes_slice(value):
            freeze(cx, value)
            freeze_slices(cx, (value.value,))


def takes_names(recv: Type, method: str) -> bool:
    return (isinstance(recv, DictT) and method == "update") or (recv == BYTES and method == "hex")


def static_method(cx: FnCtxt, f: ast.Attribute) -> Func | None:
    owner, var = static_owner(cx, f.value)
    callee = cx.funcs.get(f"{owner}.{f.attr}")
    if var is None and owner is not None and (callee is None or callee.receiver):
        raise error_at(
            f, Code.INVALID_CALL, f"`{owner}.{f.attr}` is not a static method", help_only("call it on an instance")
        )
    return callee if callee is not None and not callee.receiver else None


def invoke(cx: FnCtxt, e: ast.Call, callee: Func, params: list[Param], what: str) -> Type:
    prepare_arguments(cx, e, callee)
    if callee.patterns and callee.template is None:
        return call_generic(cx, e, callee, params)
    bind_call(cx, e, params, what, qualified_name(callee))
    given = cx.arguments.get(e, e.args)
    learn_arguments(cx, callee, params, given)
    for a, p in zip(given, params, strict=False):
        passed_mode(cx, a, p)
    typed_arguments(cx, e, [(p.type, p.mode) for p in params], what)
    return called_result(cx, e, callee)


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
        return METHODS[owner](cx, e, f, name, recv)
    if name == "copy":
        receive(cx, f.value, recv, Mode.READ)
        require_owned_copy(cx, f, e, f.value, recv)
        check_shallow_copy(e, f, recv)
        typed_arguments(cx, e, [], "`copy`")
        return recv
    owners = [kind for kind, names in METHOD_OWNERS.items() if name in names]
    if name in ("format", "format_map") and recv == STR:
        raise error_at(
            f,
            Code.INVALID_FORMAT,
            f"`{name}` takes a literal template, which typethon checks when it compiles",
            help_only(f"write the template where `{name}` is called, or write an f-string"),
        )
    if name == "decode" and recv == STR:
        advice = help_only('open the file with `open(path, "rb")` to read bytes')
        raise error_at(f, Code.UNRESOLVED_ATTRIBUTE, "a str has no method `decode`, which reads bytes", advice)
    if not owners:
        if isinstance(recv, OptT):
            require_value(recv, f.value)
        raise error_at(f, Code.UNRESOLVED_ATTRIBUTE, f"unknown method `{name}`")
    raise error_at(
        f,
        Code.UNRESOLVED_ATTRIBUTE,
        f"`{name}` needs a {' or '.join(owners)}, got {show(recv)}",
        member_help(recv) or as_table(cx, f.value, recv),
    )


def uncopied(cx: FnCtxt, t: Type) -> str:
    parts = list(reached_types(cx.classes, t))
    raises = any(part in (FILE, BFILE) or isinstance(part, TaskT) for part in parts)
    if raises or runs_user_code(cx.funcs, cx.classes, t, ("__reduce__",)):
        return COPY_RAISES
    found = [cx.libraries.object_type(part.name).rules.uncopied for part in parts if isinstance(part, ClassT)]
    return next(filter(None, found), "")


def require_owned_copy(cx: FnCtxt, node: ast.AST, call: ast.Call, value: ast.expr, t: Type) -> None:
    if is_copy(t) and not cx.current().type_args:
        text = source_text(value)
        fix = Fix(f"use `{text}` itself", Applicability.UNSAFE, (replaced(call, text),))
        raise error_at(node, Code.INVALID_COPY, f"{show(t)} values are copied automatically", fix)


def require_copied_whole(cx: FnCtxt, node: ast.AST, t: Type) -> None:
    outcome = uncopied(cx, t)
    if outcome:
        advice = help_only("pass the object itself to the code that needs it")
        raise error_at(node, Code.INVALID_COPY, f"copying {show(t)} {outcome}", advice)


def copy_fix(call: ast.expr, hint: str) -> Fix:
    needs = (("copy", ""),) if hint.startswith("copy.") else ()
    return Fix(f"use `{hint}`", Applicability.UNSAFE, (replaced(call, hint),), needs)


def check_shallow_copy(call: ast.Call, f: ast.Attribute, t: Type) -> None:
    fix = copy_fix(call, copy_call(t, source_text(f.value)))
    if t == STR:
        raise error_at(f, Code.INVALID_COPY, "a str has no `.copy()` in CPython", fix)
    if not isinstance(t, ListT | DictT | SetT):
        raise error_at(f, Code.INVALID_COPY, f"{show(t)} has no `.copy()` in CPython", fix)
    if shared_items(t):
        raise error_at(f, Code.SHARED_REFERENCE, f"`.copy()` copies only the outer {show(t)} in CPython", fix)


def distinct_new(cx: FnCtxt, e: ast.Call, name: str) -> Type:
    callee = cx.funcs[f"{name}{QUALIFIER}{MAKE}"]
    e.func = loaded(callee.name, e.func)
    return call_named(cx, e, callee.name)


def special_call(cx: FnCtxt, e: ast.Call, name: str) -> Type:
    if name == "open":
        return open_file(cx, e)
    if name == "input":
        return input_line(cx, e)
    if name == "$throw":
        return throw_item(cx, e)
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


def generic_called(cx: FnCtxt, e: ast.Call) -> str | None:
    f = e.func
    if isinstance(f, ast.Name) and f.id in cx.generic_classes and e not in cx.assembled:
        return f.id
    return None


def constructor_params(cx: FnCtxt, name: str) -> list[Param]:
    init = cx.funcs.get(f"{name}.__init__")
    if init is not None:
        return init.params
    return field_params(cx.classes[name])


def construct_generic(cx: FnCtxt, e: ast.Call, name: str, expected: Type | None) -> Type:
    wanted = instance_named(cx, name, expected, e)
    if wanted is not None:
        return call_named(cx, e, wanted)
    params = constructor_params(cx, name)
    given = given_arguments(cx, e, params, name)
    bound: dict[str, Type] = {}
    got = [inferred_argument(cx, a, p, bound) for a, p in zip(given, params, strict=True)]
    missing = [p for p in cx.generic_classes[name] if p not in bound]
    if missing:
        raise error_at(
            e,
            Code.INVALID_GENERIC,
            f"no argument says what `{missing[0]}` of `{name}` is",
            help_only(f"name the types, as `{name}[{', '.join(cx.generic_classes[name])}](...)`"),
        )
    inst = instance_of(cx, name, tuple(bound[p] for p in cx.generic_classes[name]), e).name
    for a, p, typed in zip(given, constructor_params(cx, inst), got, strict=True):
        t = lent_argument(cx, a, p.type, p) if typed is None else typed
        if t != p.type and cx.enter.coerce(cx, a, t, p.type, p.mode) != p.type:
            raise error_at(
                a, Code.INVALID_ARGUMENT_TYPE, f"`{p.name}` of `{inst}` must be {show(p.type)}, got {show(t)}"
            )
    init = cx.funcs.get(f"{inst}.__init__")
    return called_result(cx, e, init) if init is not None else new_object(cx, e, inst)


def inferred_argument(cx: FnCtxt, a: ast.expr, p: Param, bound: dict[str, Type]) -> Type | None:
    if not generic_in(cx, p.type):
        return lent_argument(cx, a, p.type, p)
    if isinstance(a, ast.Constant) and a.value is None:
        return None
    got = lent_argument(cx, a, None, p)
    unify_type(cx, p.type, got, bound, a)
    return got


def infer_Call(cx: FnCtxt, e: ast.Call, expected: Type | None, use: Mode) -> Type:
    if empty_set(e):
        assert isinstance(e.func, ast.Name)
        if not isinstance(expected, SetT):
            raise error_at(
                e,
                Code.MISSING_ANNOTATION,
                f"cannot infer the type of `{e.func.id}()`",
                help_only(f"annotate it like `s: {e.func.id}[int] = {e.func.id}()`"),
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
MODULE_CALLS: dict[str, Callable[[FnCtxt, ast.Call, ast.Attribute], Type]] = {
    "copy": deepcopy,
    "bytes": bytes_static,
    "int": int_static,
    "float": float_static,
    "str": str_static,
}
