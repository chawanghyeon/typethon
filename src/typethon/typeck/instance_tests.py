import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, error_at, help_only
from typethon.middle.program import UNFINISHED, InstanceOf, Rewrite
from typethon.middle.types import (
    BOOL,
    BUILTIN_CLASSES,
    JSONV,
    NONE,
    STR,
    BoxFnT,
    ClosureT,
    DynT,
    FnT,
    Mode,
    OptT,
    Type,
    UnionT,
    present,
    runtime_class,
    runtime_lineage,
    show,
    union_member,
)
from typethon.syntax.annotation_parts import annotation_members
from typethon.syntax.arguments import second_of_two
from typethon.syntax.astutil import named, placed, source_text
from typethon.typeck.any_values import any_test
from typethon.typeck.conditions import assigned, narrowed_to, narrowing, unnarrowed
from typethon.typeck.exception_values import exception_test
from typethon.typeck.instances import instance_named
from typethon.typeck.lineage import ancestor_classes, class_type, lineage, lineage_of, method_named
from typethon.typeck.method_calls import operator_call, rewrite_as
from typethon.typeck.narrowing import held_members, path_key
from typethon.typeck.state import FnCtxt, Narrowed
from typethon.typeck.variables import names_function, not_type_var, visible


def type_name(cx: FnCtxt, e: ast.Attribute) -> Type:
    call = e.value
    assert isinstance(call, ast.Call)
    if call.keywords or len(call.args) != 1 or isinstance(call.args[0], ast.Starred):
        raise error_at(call, Code.INVALID_CALL, "`type` takes one value, as in `type(x).__name__`")
    value = call.args[0]
    if named(value, (UNFINISHED,)) and cx.self_type is not None:
        read_as(cx, value, cx.self_type)
    elif isinstance(value, ast.Constant) and value.value is None:
        read_as(cx, value, NONE)
    else:
        t = cx.enter.expr(cx, value, None, Mode.READ)
        if t == NONE:
            raise error_at(value, Code.INVALID_CALL, "`type` takes a value, and this call returns None")
        if t == JSONV:
            return rewrite_as(cx, e, Rewrite(operator_call(cx, e, "kind", [value], t)[0]))
    return STR


def read_as(cx: FnCtxt, value: ast.expr, t: Type) -> Type:
    cx.types[value], cx.uses[value] = t, Mode.READ
    return t


def one_class(e: ast.Call) -> CompileError:
    return error_at(
        e,
        Code.INVALID_CALL,
        "`isinstance` takes an object and one class: a builtin type or a class the program defines",
        help_only("test one class at a time, and join the tests with `or`"),
    )


def tested_classes(cx: FnCtxt, e: ast.Call) -> list[ast.Name]:
    given = e.args[1] if len(e.args) == 2 and not e.keywords else None
    parts = given.elts if isinstance(given, ast.Tuple) else annotation_members(given)
    names = [part for part in parts if isinstance(part, ast.Name)]
    for name in names:
        not_type_var(cx, name)
    known = {*cx.classes, *cx.record_nodes, *BUILTIN_CLASSES, *cx.libraries.types}
    fits = bool(names) and len(names) == len(parts) and all(name.id in known for name in names)
    return names if fits else []


def instance_call(cx: FnCtxt, e: ast.Call) -> Type:
    single = second_of_two(e)
    if isinstance(single, ast.Name) and exception_test(cx, e, single):
        return BOOL
    classes = tested_classes(cx, e)
    if not classes:
        raise one_class(e)
    value = e.args[0]
    t = unnarrowed(cx, value) if assigned(cx, value) else cx.enter.expr(cx, value, None, Mode.READ)
    if t == JSONV:
        return any_test(cx, e, value, classes)
    if t == OptT(JSONV) and path_key(cx, value) is not None:
        return optional_any_test(cx, e, value)
    union, names = present(t), [instance_named(cx, n.id, t, e) or n.id for n in classes]
    if isinstance(union, UnionT):
        return variant_test(cx, e, union, t, names)
    if len(classes) > 1:
        raise one_class(e)
    return class_test(cx, e, value, t, names[0])


def optional_any_test(cx: FnCtxt, e: ast.Call, value: ast.expr) -> Type:
    test = placed(ast.Call(e.func, [cx.bindings.copied(value), e.args[1]], []), e)
    held = placed(ast.Compare(value, [ast.IsNot()], [ast.Constant(None)]), e)
    both = placed(ast.BoolOp(ast.And(), [held, test]), e)
    cx.enter.expr(cx, both, BOOL, Mode.READ)
    cx.instance_tests[e] = narrowing(cx, both)
    return rewrite_as(cx, e, Rewrite(both))


def class_test(cx: FnCtxt, e: ast.Call, value: ast.expr, t: Type, cls: str) -> Type:
    inner = t.inner if isinstance(t, OptT) else t
    always = (e in cx.class_tests or inner != t) and cls in lineage_of(cx, inner)
    base = None if always else tested_class(cx, value, inner, cls)
    narrowed = inner if always else class_type(cx, cls)
    key = path_key(cx, value)
    if key is not None and narrowed != t:
        cx.instance_tests[e] = ({key: narrowed}, {})
        if isinstance(narrowed, DynT) and base is not None:
            cx.downcasts.setdefault((base, cls), e)
    cx.calls[e] = InstanceOf(cls, always, inner != t)
    return BOOL


def callable_call(cx: FnCtxt, e: ast.Call) -> Type:
    if len(e.args) != 1 or e.keywords:
        raise error_at(e, Code.INVALID_CALL, "`callable` takes one value")
    value = e.args[0]
    var = visible(cx, value) if isinstance(value, ast.Name) else None
    if names_function(cx, value) or (var is not None and isinstance(var.type, FnT | BoxFnT)):
        cx.calls[e] = InstanceOf("callable", always=True)
        return BOOL
    t = cx.enter.expr(cx, value, None, Mode.READ)
    if isinstance(t, OptT):
        raise error_at(
            e,
            Code.INVALID_CALL,
            f"`callable` is decided when compiling, and {show(t)} may or may not hold a function",
            help_only("test `is None` first"),
        )
    held = isinstance(t, FnT | ClosureT | BoxFnT) or method_named(cx, t, "__call__") is not None
    cx.calls[e] = InstanceOf("callable", always=held, never=not held)
    return BOOL


def variant_test(cx: FnCtxt, e: ast.Call, union: UnionT, t: Type, classes: list[str]) -> Type:
    value = e.args[0]
    never = next((cls for cls in classes if union_member(union, cls) is None), None)
    if never is not None:
        raise error_at(
            value,
            Code.INVALID_ARGUMENT_TYPE,
            f"this {show(union)} value is never a `{never}`, so the test is always False",
            help_only(f"test one of {', '.join(f'`{runtime_class(m)}`' for m in union.members)}"),
        )
    fits = [i for i, m in enumerate(union.members) if set(classes) & set(runtime_lineage(m))]
    held = held_members(cx, value, t)
    chosen = [i for i in fits if union.members[i] in held] or fits
    key = path_key(cx, value)
    if key is not None:
        picked = [union.members[i] for i in chosen]
        left = [m for m in held if m not in picked]
        whole: Narrowed = {key: union} if len(picked) > 1 and union != t else {}
        cx.instance_tests[e] = ({**whole, **narrowed_to(key, picked)}, narrowed_to(key, left) if left else {})
    ruled_out = tuple(i for i in fits if i not in chosen)
    cx.calls[e] = InstanceOf(classes[0], optional=union != t, variants=tuple(chosen), ruled_out=ruled_out)
    return BOOL


def tested_class(cx: FnCtxt, value: ast.expr, t: Type, cls: str) -> str:
    if isinstance(t, OptT) and (isinstance(t.inner, DynT | UnionT) or t.inner == JSONV):
        raise error_at(
            value,
            Code.OPTIONAL_VALUE,
            f"`isinstance` tests an object, and this {show(t)} may be None",
            help_only(f"test `{source_text(value)} is not None and isinstance(...)`"),
        )
    if not isinstance(t, DynT):
        problem = f"this value is always {show(t)}, so the test has one answer"
        hint = "annotate the value with a union or a class that has subclasses, or remove the test"
    elif cls in lineage(cx, t.name):
        problem = f"every `{t.name}` is a `{cls}`, so the test is always True"
        hint = "remove the test"
    elif cls not in cx.classes or t.name not in ancestor_classes(cx, cls):
        problem = f"a `{t.name}` is never a `{cls}`, so the test is always False"
        hint = f"test a value annotated with a class that `{cls}` inherits from"
        if cls in cx.module.markers.mixins:
            problem = f"`{cls}` is a base after the first of a class, and objects stand in only for first bases"
            hint = f"test the first base of the class that extends `{cls}`"
    else:
        return t.name
    raise error_at(value, Code.INVALID_ARGUMENT_TYPE, problem, help_only(hint))
