import ast
import builtins
from dataclasses import replace

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, Fix, error_at, help_only, inside_library, span_of, top_of
from typethon.middle.exceptions import ancestors, may_be_both
from typethon.middle.function_names import UNFINISHED
from typethon.middle.program import InstanceOf, Rewrite
from typethon.middle.special import EXTENDS, family
from typethon.middle.types import (
    BOOL,
    BUILTIN_CLASSES,
    FLOAT,
    INT,
    JSONV,
    NONE,
    STR,
    BoxFnT,
    ClassT,
    ClosureT,
    DynT,
    EitherT,
    EnumT,
    FnT,
    ListT,
    Mode,
    NewT,
    OpaqueT,
    OptT,
    TupleT,
    Type,
    UnionT,
    VarTupleT,
    class_name,
    members_of,
    present,
    runtime_class,
    runtime_lineage,
    show,
    union_member,
)
from typethon.syntax.annotation_parts import annotation_members
from typethon.syntax.arguments import second_of_two
from typethon.syntax.astutil import placed, source_text
from typethon.syntax.calls import calls_builtin
from typethon.syntax.expressions import display_items, is_place, named
from typethon.syntax.new_nodes import called, conjunction, is_present, joined_text, loaded, tuple_of
from typethon.typeck.any_paths import null_as_any
from typethon.typeck.any_values import any_test, is_kind, kind_test
from typethon.typeck.arguments import read_again
from typethon.typeck.conditions import assigned, narrowed_to, narrowing, unnarrowed
from typethon.typeck.constant_tests import without_test
from typethon.typeck.distinct import distinct_classes, untold
from typethon.typeck.exception_values import caught_object, exception_test
from typethon.typeck.instances import instance_named
from typethon.typeck.lineage import below, class_type, lineage, lineage_of, method_named
from typethon.typeck.method_calls import base_type, operator_call, rewrite_as
from typethon.typeck.narrowing import KIND_TYPES, held_members, path_key
from typethon.typeck.never_returns import recover
from typethon.typeck.places import is_variable_place
from typethon.typeck.state import FnCtxt, Narrowed
from typethon.typeck.variables import (
    CLASS_PATH,
    is_type_call,
    names_exception,
    names_function,
    not_type_var,
    unshown_class,
    visible,
)

KIND_OF_ITEMS = ("list", "tuple", "str", "bytes")
ABSTRACT_CLASSES = {
    "Mapping": ("dict",),
    "MutableMapping": ("dict",),
    "Sequence": KIND_OF_ITEMS,
    "MutableSequence": ("list",),
    "Set": ("set", "frozenset"),
    "MutableSet": ("set",),
    "Iterable": (*KIND_OF_ITEMS, "dict", "set", "frozenset"),
}
ABSENT = ("memoryview", "complex", "type")
JSON_CLASSES = (dict, list, tuple, str, int, float, bool)
NOT_JSON = tuple(
    name
    for name, made in vars(builtins).items()
    if isinstance(made, type) and not issubclass(made, (*JSON_CLASSES, BaseException)) and made is not object
)
HANDLED = "only the handler that caught a `{}` can test its class, and not a function it was passed on to"
AS_EXCEPTION = help_only("annotate the value as `Exception`, which keeps the class that was raised")
NO_TEST = help_only("annotate the value with a union or a class that has subclasses, or remove the test")
EXACT = "exact"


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
        if (either := next((m for m in members_of(present(t) or NONE) if isinstance(m, EitherT)), None)) is not None:
            raise untold(cx, call, value, either)
        if e.attr == CLASS_PATH:
            return class_path(cx, e, t)
        if method_named(cx, t, "$type_name") is not None:
            return rewrite_as(cx, e, Rewrite(operator_call(cx, e, "$type_name", [value], t)[0]))
    return STR


def class_path(cx: FnCtxt, e: ast.Attribute, t: Type) -> Type:
    held = present(t)
    members = held.members if isinstance(held, UnionT) else [held]
    modules = {module_of(cx, m) for m in members}
    call = e.value
    assert isinstance(call, ast.Call)
    if len(modules) > 1 or None in modules or (isinstance(t, OptT) and modules != {""} and not is_place(call.args[0])):
        raise unshown_class(e)
    name = placed(ast.Attribute(call, "__name__", ast.Load()), e)
    before = "".join(f"{module}." for module in modules if module)
    parts: list[str | ast.expr] = [before] if before else []
    if before and isinstance(t, OptT):
        texts = placed(ast.Constant(before), e), placed(ast.Constant(""), e)
        parts = [placed(ast.IfExp(is_present(read_again(cx, call.args[0]), e), *texts), e)]
    made = joined_text([*parts, name], e)
    cx.enter.expr(cx, made, STR, Mode.READ)
    return rewrite_as(cx, e, Rewrite(made))


def module_of(cx: FnCtxt, t: Type | None) -> str | None:
    if isinstance(t, NewT) and t.twin is not None and t.twin.text_class:
        return None
    if t is None or t == JSONV or isinstance(t, NewT) or class_name(t) in BUILTIN_CLASSES:
        return ""
    node = cx.classes[t.name].node if isinstance(t, ClassT | DynT) and t.name in cx.classes else None
    return None if node is None or inside_library(node) else top_of(cx.errors.tops, span_of(node).file).module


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


def collected(cx: FnCtxt, t: Type, kind: str) -> list[str]:
    marked = [name for name, made in cx.classes.items() if kind in vars(made.node).get(EXTENDS, ())]
    held = [m for m in members_of(t) if isinstance(m, ClassT | DynT) and m != JSONV]
    return [n for m in held for n in ([m.name] if m.name in marked else family(cx.classes, m)) if n in marked]


def concrete_classes(cx: FnCtxt, e: ast.Call) -> None:
    given = second_of_two(e)
    parts = given.elts if isinstance(given, ast.Tuple) else annotation_members(given)
    abstract = [p.id for p in parts if isinstance(p, ast.Name) and p.id in ABSTRACT_CLASSES]
    if not abstract or any(name in cx.classes for name in abstract):
        return
    t = present(cx.enter.expr(cx, e.args[0], None, Mode.READ))
    held = tuple(KIND_TYPES) if t == JSONV else runtime_kinds(cx, t, plain="Iterable" in abstract)
    if t is None or held is None:
        return
    found: list[ast.expr] = []
    for part in parts:
        if not isinstance(part, ast.Name) or part.id not in ABSTRACT_CLASSES:
            found.append(part)
            continue
        kinds = [kind for kind in ABSTRACT_CLASSES[part.id] if kind in held]
        found += [loaded(name, part) for name in (*kinds, *collected(cx, t, part.id))]
    e.args[1] = tuple_of(found or [loaded(ABSTRACT_CLASSES[abstract[0]][0], e.args[1])], e.args[1])


def never_named(cx: FnCtxt, part: ast.expr, names: tuple[str, ...]) -> str | None:
    if not isinstance(part, ast.Name) or (part.id in cx.classes and part.id not in cx.errors.shown):
        return None
    spelled = cx.errors.shown.get(part.id, part.id)
    return spelled if spelled in names else None


def tested_type(cx: FnCtxt, value: ast.expr) -> Type:
    return unnarrowed(cx, value) if assigned(cx, value) else cx.enter.expr(cx, value, None, Mode.READ)


def possible_classes(cx: FnCtxt, e: ast.Call) -> None:
    given = second_of_two(e)
    parts = given.elts if isinstance(given, ast.Tuple) else annotation_members(given)
    if not any(never_named(cx, part, (*ABSENT, *NOT_JSON)) for part in parts):
        return
    t = present(tested_type(cx, e.args[0]))
    if t is None or isinstance(t, FnT | ClosureT | BoxFnT):
        return
    never = [never_named(cx, part, (*ABSENT, *NOT_JSON) if t == JSONV else ABSENT) for part in parts]
    left = [part for part, name in zip(parts, never, strict=True) if name is None]
    if not left:
        raise error_at(e.args[0], Code.INVALID_ARGUMENT_TYPE, never_one(t, never), without_test(cx, e, False, False))
    if len(left) < len(parts):
        e.args[1] = tuple_of(left, e.args[1])


def never_one(t: Type, names: list[str | None]) -> str:
    if t != JSONV:
        return one_answer(t)
    held = f"an `Any` holds a JSON value and never a `{names[0]}`, so the test is always False"
    return f"{held}; a parameter that is given one names it in a union in place of `Any`"


def plain_object(cx: FnCtxt, t: Type | None) -> bool:
    made = cx.classes.get(t.name) if isinstance(t, ClassT | DynT) and t != JSONV else None
    if made is None or made.typed or inside_library(made.node):
        return False
    return made.name not in cx.instances and made.name not in cx.bounds


def runtime_kinds(cx: FnCtxt, t: Type | None, *, plain: bool) -> tuple[str, ...] | None:
    members = t.members if isinstance(t, UnionT) else (t,)
    kinds = [m for m in members if m is not None and not isinstance(m, ClassT | DynT | OpaqueT)]
    if any(plain or not plain_object(cx, m) for m in members if m not in kinds):
        return None
    return tuple(name for m in kinds for name in runtime_lineage(m))


def tested_classes(cx: FnCtxt, e: ast.Call) -> list[ast.Name]:
    given = e.args[1] if len(e.args) == 2 and not e.keywords else None
    parts = given.elts if isinstance(given, ast.Tuple) else annotation_members(given)
    names = [part for part in parts if isinstance(part, ast.Name)]
    for name in names:
        not_type_var(cx, name)
    distinct = [name for name in cx.new_types if cx.libraries.distinct_named(name) is not None]
    known = {*cx.classes, *cx.enums, *cx.record_nodes, *BUILTIN_CLASSES, *cx.libraries.types, *distinct}
    known |= {name.id for name in names if cx.libraries.scoped_type(name.id, cx.module.brought) is not None}
    fits = bool(names) and len(names) == len(parts) and all(name.id in known for name in names)
    return names if fits else []


def instance_call(cx: FnCtxt, e: ast.Call) -> Type:
    single = second_of_two(e)
    if isinstance(single, ast.Name) and names_exception(cx, single.id):
        return exception_instance(cx, e, single)
    return class_instance(cx, e)


def class_instance(cx: FnCtxt, e: ast.Call) -> Type:
    if exceptions_named(cx, e):
        return one_by_one(cx, e)
    concrete_classes(cx, e)
    possible_classes(cx, e)
    classes = tested_classes(cx, e)
    if not classes:
        raise one_class(e)
    value = e.args[0]
    t = tested_type(cx, value)
    if t == JSONV:
        return any_test(cx, e, value, classes)
    if t == OptT(JSONV) and path_key(cx, value) is not None:
        return optional_any_test(cx, e, value)
    if t == OptT(JSONV):
        e.args[0] = null_as_any(cx, value)
        cx.enter.expr(cx, e.args[0], None, Mode.READ)
        return any_test(cx, e, e.args[0], classes)
    union, names = present(t), [instance_named(cx, n.id, t, e) or n.id for n in classes]
    names = (
        [runtime_class(union)]
        if e in cx.class_tests and isinstance(union, ListT)
        else distinct_classes(cx, e, t, names)
    )
    if isinstance(union, UnionT):
        return variant_test(cx, e, union, t, names)
    return any_class_test(cx, e, t, names)


def any_class_test(cx: FnCtxt, e: ast.Call, t: Type, names: list[str]) -> Type:
    inner, value = t.inner if isinstance(t, OptT) else t, e.args[0]
    held = [name for name in names if name in lineage_of(cx, inner)]
    if len(names) > 1 and not held and isinstance(inner, DynT) and path_key(cx, value) is not None:
        return one_by_one(cx, e)
    return class_test(cx, e, value, t, (held or names)[0])


def text_not_exception(e: ast.Call, tested: ast.Name) -> CompileError:
    text = source_text(e.args[0])
    return error_at(
        e,
        Code.INVALID_ARGUMENT_TYPE,
        f"`{text}` is a str here and never a `{source_text(tested)}`, so the test is always False",
        help_only(f'test what the text says, as `"timed out" in {text}`, and leave this test out'),
    )


def exception_instance(cx: FnCtxt, e: ast.Call, tested: ast.Name) -> Type:
    if exception_test(cx, e, tested):
        return BOOL
    t = cx.types[e.args[0]]
    if isinstance(t, DynT) and t.name in cx.module.thrown.bases:
        raise error_at(e, Code.INVALID_CALL, HANDLED.format(show(t)), AS_EXCEPTION)
    if t == STR:
        raise text_not_exception(e, tested)
    if not isinstance(t, ClassT) or t.name not in cx.module.thrown.bases:
        raise one_class(e)
    held = tested.id in ancestors(t.name, cx.exceptions)
    key = path_key(cx, e.args[0])
    caught = key in cx.bindings.handlers.values()
    maybe = not held and caught and may_be_both(t.name, tested.id, cx.exceptions)
    if maybe and not caught_object(cx, e.args[0]):
        raise error_at(
            e,
            Code.UNSUPPORTED_SYNTAX,
            f"`{source_text(e.args[0])}` is assigned or deleted in this handler, so its class is not known here",
            help_only("give the new value another name"),
        )
    if maybe and key is not None and t.name in ancestors(tested.id, cx.exceptions):
        cx.instance_tests[e] = ({key: cx.libraries.object_type(tested.id)}, {})
    cx.calls[e] = InstanceOf(tested.id, always=held, never=not held and not maybe)
    return BOOL


def exceptions_named(cx: FnCtxt, e: ast.Call) -> bool:
    given = second_of_two(e)
    parts = given.elts if isinstance(given, ast.Tuple) else annotation_members(given)
    known = [isinstance(part, ast.Name) and names_exception(cx, part.id) for part in parts]
    return len(parts) > 1 and all(known) and path_key(cx, e.args[0]) is not None


def one_by_one(cx: FnCtxt, e: ast.Call) -> Type:
    value, given = e.args
    parts = given.elts if isinstance(given, ast.Tuple) else annotation_members(given)
    tests: list[ast.expr] = [placed(ast.Call(e.func, [cx.bindings.copied(value), p], []), e) for p in parts]
    either = placed(ast.BoolOp(ast.Or(), tests), e)
    cx.enter.expr(cx, either, BOOL, Mode.READ)
    return rewrite_as(cx, e, Rewrite(either))


def optional_any_test(cx: FnCtxt, e: ast.Call, value: ast.expr) -> Type:
    test = placed(ast.Call(e.func, [cx.bindings.copied(value), e.args[1]], []), e)
    both = conjunction([is_present(value, e), test], e)
    cx.enter.expr(cx, both, BOOL, Mode.READ)
    cx.instance_tests[e] = narrowing(cx, both)
    return rewrite_as(cx, e, Rewrite(both))


def class_test(cx: FnCtxt, e: ast.Call, value: ast.expr, t: Type, cls: str) -> Type:
    if EXACT in vars(e):
        held = path_key(cx, value)
        cx.instance_tests[e] = ({} if held is None else narrowed_to(held, [ClassT(cls)]), {})
        cx.calls[e] = InstanceOf(cls, False, False)
        return BOOL
    inner = t.inner if isinstance(t, OptT) else t
    always = (e in cx.class_tests or inner != t) and cls in lineage_of(cx, inner)
    base = None if always else tested_class(cx, e, inner, cls)
    always = base is None
    narrowed = inner if always else class_type(cx, cls)
    key = path_key(cx, value)
    if key is not None and narrowed != t:
        cx.instance_tests[e] = ({key: narrowed}, {})
        if isinstance(narrowed, DynT) and base is not None:
            cx.downcasts.setdefault((base, cls), e)
    cx.calls[e] = InstanceOf(cls, always, inner != t)
    return BOOL


def types_named(e: ast.Compare) -> list[ast.Name]:
    right = e.comparators[0]
    many = isinstance(e.ops[0], ast.In | ast.NotIn) and isinstance(right, ast.Tuple | ast.List | ast.Set)
    parts = display_items(right) if many else [right] if isinstance(e.ops[0], ast.Is | ast.IsNot) else []
    names = [part for part in parts if isinstance(part, ast.Name) and part.id in KIND_TYPES]
    return names if len(names) == len(parts) else []


def type_test(cx: FnCtxt, e: ast.Compare) -> Type | None:
    call, tested = e.left, types_named(e)
    if not is_type_call(cx, call) or not tested or not isinstance(call, ast.Call):
        return None
    if len(call.args) != 1 or call.keywords:
        return None
    value, negate = call.args[0], isinstance(e.ops[0], ast.IsNot | ast.NotIn)
    names = [name.id for name in tested]
    t = cx.enter.expr(cx, value, None, Mode.READ)
    if t == JSONV:
        kinds = f"type {'|'.join(names)}"
        return kind_test(cx, e, value, names, Rewrite(is_kind(cx, e, value, kinds), negate=negate))
    held = [m for m in members_of(present(t) or t) if m != NONE]
    if any(runtime_class(m) not in names and set(names) & set(runtime_lineage(m)) for m in held):
        return None
    if len(held) > 1 or isinstance(t, OptT):
        met = tested if JSONV in held else [n for n in tested if n.id in map(runtime_class, held)]
        return member_type_test(cx, e, value, met, negate)
    answer = runtime_class(t) in names
    same = all(same_in_cpython(cx, t, name) for name in names)
    fix = without_test(cx, e, answer != negate, all(certain(t, name) for name in names)) if same else NO_TEST
    recover(cx, error_at(value, Code.INVALID_ARGUMENT_TYPE, one_answer(t), fix))
    return BOOL


def member_type_test(cx: FnCtxt, e: ast.Compare, value: ast.expr, held: list[ast.Name], negate: bool) -> Type:
    classes = tuple_of([*held], e) if len(held) != 1 else held[0]
    if not held:
        problem = f"this {show(cx.types[value])} value has none of these types, so the test has one answer"
        raise error_at(value, Code.INVALID_ARGUMENT_TYPE, problem, NO_TEST)
    test = called("isinstance", [cx.bindings.copied(value), classes], e)
    cx.enter.expr(cx, test, BOOL, Mode.READ)
    when_true, when_false = narrowing(cx, test)
    cx.instance_tests[e] = (when_false, when_true) if negate else (when_true, when_false)
    asked = cx.rewrites.get(test, Rewrite(test))
    return rewrite_as(cx, e, replace(asked, negate=asked.negate != negate))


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
    never = [cls for cls in classes if union_member(union, cls) is None]
    if never == classes:
        problem = f"this {show(union)} value is never a `{never[0]}`, so the test is always False"
        raise error_at(value, Code.INVALID_ARGUMENT_TYPE, problem, answer_fix(cx, e, union, False))
    doubtful = next((cls for cls in never if not all(surely_never(cx, m, cls) for m in union.members)), None)
    if doubtful is not None:
        problem = f"this {show(union)} value is never a `{doubtful}`, so testing it finds nothing"
        hint = help_only(f"test one of {', '.join(f'`{runtime_class(m)}`' for m in union.members)}")
        raise error_at(value, Code.INVALID_ARGUMENT_TYPE, problem, hint)
    return members_test(cx, e, union, t, [cls for cls in classes if cls not in never])


def surely_never(cx: FnCtxt, t: Type, cls: str) -> bool:
    inherited = isinstance(t, ClassT | DynT) and cls in cx.classes and below(cx, t.name, cls)
    return certain(t, cls) and not inherited and same_in_cpython(cx, t, cls)


def members_test(cx: FnCtxt, e: ast.Call, union: UnionT, t: Type, classes: list[str]) -> Type:
    value = e.args[0]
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


def certain(t: Type, cls: str) -> bool:
    return not ((t == FLOAT and cls in ("int", "float", "bool")) or (t == INT and cls == "bool"))


def same_in_cpython(cx: FnCtxt, t: Type, cls: str) -> bool:
    if isinstance(t, NewT):
        return False
    if cls in lineage_of(cx, t):
        return True
    if isinstance(t, ClassT | DynT):
        owner = cx.classes.get(t.name)
        plain = owner is not None and not owner.typed and not inside_library(owner.node)
        return plain and cls not in cx.module.markers.mixins
    record = isinstance(t, TupleT | VarTupleT) and cls in cx.record_nodes
    return not record and not isinstance(t, EnumT | OpaqueT)


def one_answer(t: Type) -> str:
    return f"this value is always {show(t)}, so the test has one answer"


def answer_fix(cx: FnCtxt, e: ast.Call, t: Type, answer: bool) -> Fix:
    if isinstance(t, EitherT):
        return without_test(cx, e, answer)
    held = t.members if isinstance(t, UnionT) else (t,)
    pairs = [(m, name.id) for m in held for name in tested_classes(cx, e)]
    if not all(same_in_cpython(cx, m, cls) for m, cls in pairs):
        return NO_TEST
    return without_test(cx, e, answer, all(certain(m, cls) for m, cls in pairs))


def answered(cx: FnCtxt, e: ast.Call, t: Type, answer: bool, problem: str) -> None:
    fix = answer_fix(cx, e, t, answer)
    error = error_at(e.args[0], Code.INVALID_ARGUMENT_TYPE, problem, fix)
    if not (answer and fix.edits):
        raise error
    recover(cx, error)


def tested_class(cx: FnCtxt, e: ast.Call, t: Type, cls: str) -> str | None:
    value = e.args[0]
    if isinstance(t, OptT) and (isinstance(t.inner, DynT | UnionT) or t.inner == JSONV):
        raise error_at(
            value,
            Code.OPTIONAL_VALUE,
            f"`isinstance` tests an object, and this {show(t)} may be None",
            help_only(f"test `{source_text(value)} is not None and isinstance(...)`"),
        )
    if not isinstance(t, DynT):
        problem = one_answer(t)
        return answered(cx, e, t, cls in lineage_of(cx, t), problem)
    if cls in lineage(cx, t.name):
        return answered(cx, e, t, True, f"every `{t.name}` is a `{cls}`, so the test is always True")
    if cls in cx.classes and below(cx, t.name, cls):
        return t.name
    if cls in cx.module.markers.mixins:
        problem = f"`{cls}` is one of several bases, and an object stands in only for the one that builds its fields"
        hint = help_only(f"test the base with the `__init__`, or the first one, of the class that extends `{cls}`")
        raise error_at(value, Code.INVALID_ARGUMENT_TYPE, problem, hint)
    return answered(cx, e, t, False, f"a `{t.name}` is never a `{cls}`, so the test is always False")


def length_test(cx: FnCtxt, e: ast.Compare) -> Type | None:
    call, other = e.left, e.comparators[0]
    if not (calls_builtin(call, "len") and isinstance(e.ops[0], ast.Eq) and isinstance(other, ast.Constant)):
        return None
    t = base_type(cx, call.args[0]) if len(call.args) == 1 and is_variable_place(cx, call.args[0]) else None
    if not isinstance(t, TupleT):
        return None
    cx.enter.expr(cx, call, None, Mode.READ)
    answer = placed(ast.Constant(len(t.elems) == other.value), e)
    cx.enter.expr(cx, answer, None, Mode.READ)
    return rewrite_as(cx, e, Rewrite(answer))
