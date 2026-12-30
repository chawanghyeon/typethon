import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, CompileError, Fix, error_at, help_only, replaced
from typethon.middle.exceptions import ancestors
from typethon.middle.intrinsic import Intrinsic
from typethon.middle.program import InstanceOf, NewException, Rewrite
from typethon.middle.special import family, generated_from_fields, runs_user_code
from typethon.middle.types import (
    BASE_GROUP,
    BOOL,
    EXCEPTION,
    GROUPS,
    INT,
    NONE,
    STR,
    BoxFnT,
    ClassT,
    DynT,
    EnumT,
    Kind,
    LitT,
    Mode,
    OptT,
    Type,
    UnionT,
    components,
    present,
    show,
)
from typethon.syntax.astutil import placed, source_text
from typethon.syntax.calls import starred
from typethon.syntax.expressions import is_none
from typethon.syntax.new_nodes import called, is_present
from typethon.typeck.arguments import no_keywords, rewritten_call, typed_arguments
from typethon.typeck.exception_groups import GROUP_METHODS, caught_as, group_method, never_one_of, new_group
from typethon.typeck.lineage import method_named
from typethon.typeck.method_calls import receive, rewrite_as
from typethon.typeck.narrowing import RAISED, narrowed_type, path_key
from typethon.typeck.places import ATTRIBUTES, OWNERS
from typethon.typeck.state import FnCtxt
from typethon.typeck.variables import named_variable, names_exception

WHOLE = ", or a field of the class; `print`, `str` and an f-string show the whole tuple"
KEY_TYPES = (INT, BOOL, STR)


def exits(cx: FnCtxt, name: str) -> bool:
    return "SystemExit" in ancestors(name, cx.exceptions)


def message_types(cx: FnCtxt, name: str) -> tuple[Type, ...]:
    return (STR, INT) if exits(cx, name) else (STR,)


def counts(cx: FnCtxt, t: Type) -> bool:
    return t == BOOL or (isinstance(t, EnumT) and cx.enums[t.name].stands_for(INT))


def not_a_message(cx: FnCtxt, given: ast.expr, t: Type, name: str, code: Code) -> CompileError:
    leaves, held = exits(cx, name), source_text(given)
    what = f"a `{name}` holds the exit code, an int, or a message, a str" if leaves else "an exception message is a str"
    if leaves and (t == NONE or isinstance(t, OptT | UnionT)):
        advice = f"test `{held}` first, and give `{name}` an int or a str, or nothing where it is None"
        return error_at(given, code, what, help_only(advice))
    text = f"int({held})" if leaves and counts(cx, t) else f"str({held})"
    said = f"write `{text}`" if leaves else f"write its text: `{text}`"
    fix = Fix(said, Applicability.UNSAFE, (replaced(given, text),))
    return error_at(given, code, what, fix)


def new_exception(cx: FnCtxt, e: ast.Call, name: str) -> Type:
    no_keywords(e)
    if name in GROUPS:
        return new_group(cx, e, name)
    if starred(e.args) or len(e.args) > 1:
        raise error_at(e, Code.INVALID_ARGUMENTS, f"`{name}` takes at most one argument, the message")
    for given in e.args:
        keyed = "KeyError" in ancestors(name, cx.exceptions)
        t = cx.enter.expr(cx, given, None if keyed else STR, Mode.READ)
        if t not in (KEY_TYPES if keyed else message_types(cx, name)):
            if not keyed:
                raise not_a_message(cx, given, t, name, Code.INVALID_ARGUMENT_TYPE)
            what = f"a `{name}` made here holds an int, bool or str"
            raise error_at(given, Code.INVALID_ARGUMENT_TYPE, what)
    cx.calls[e] = NewException(name)
    return EXCEPTION


def native_method(cx: FnCtxt, e: ast.Call, f: ast.Attribute, name: str, recv: Type) -> Type | None:
    thrown = isinstance(recv, ClassT) and recv.name in cx.module.thrown.bases and name == "add_note"
    if recv != EXCEPTION and not thrown:
        return None
    if name not in ("add_note", *GROUP_METHODS):
        raise error_at(
            f,
            Code.UNRESOLVED_ATTRIBUTE,
            "an exception has the method `add_note`, and an `ExceptionGroup` also `split`, `subgroup` and `derive`, "
            f"not `{name}`",
        )
    no_keywords(e)
    if name in GROUP_METHODS:
        return group_method(cx, e, f, name)
    target = f.value
    key = cx.bindings.key(target) if isinstance(target, ast.Name) else None
    if key is None or key not in cx.bindings.handlers.values():
        raise error_at(
            e,
            Code.UNSUPPORTED_SYNTAX,
            "`add_note` is accepted on the name of an `except ... as` and an exception its block makes and raises",
            help_only("add the note there, or between `e = MyError(...)` and `raise e` of one block"),
        )
    cx.noted.setdefault(key, []).append(e)
    receive(cx, target, recv, Mode.READ if thrown else Mode.INOUT)
    cx.receivers.add(e)
    typed_arguments(cx, e, [(STR, Mode.READ)], "`add_note`")
    cx.calls[e] = Intrinsic.ADD_NOTE
    return NONE


def many_arguments(cx: FnCtxt, name: str) -> bool:
    line = ancestors(name, cx.exceptions)
    os_error = "OSError" in line[1:] and "TimeoutError" not in line
    return "UnicodeError" in line or BASE_GROUP in line or os_error


def reject_args(cx: FnCtxt, e: ast.Attribute, base: Type) -> None:
    caught = caught_as(cx, e.value)
    known = isinstance(base, ClassT)
    if isinstance(base, ClassT):
        caught = (base.name,)
    if known or (caught and all(many_arguments(cx, name) for name in caught)):
        text = source_text(e.value)
        whole = f"read `str({text})`, the whole message{WHOLE if known else ''}"
        grouped = BASE_GROUP in ancestors(caught[0], cx.exceptions)
        raise error_at(
            e,
            Code.UNRESOLVED_ATTRIBUTE,
            f"`args` of `{caught[0]}` is not one text in CPython, and typethon keeps only the message",
            help_only(f"read `{text}.message` and `{text}.exceptions`" if grouped else whole),
        )


def library_attribute(cx: FnCtxt, e: ast.Attribute) -> Type | None:
    readers = {cx.libraries.error_attributes.get((name, e.attr)) for name in caught_as(cx, e.value)}
    reader = next(iter(readers), None)
    if reader is None or len(readers) > 1:
        return None
    return rewritten_call(cx, e, called(reader, [called("str", [e.value], e)], e))


def reads_tested(cx: FnCtxt, e: ast.Attribute) -> None:
    tested = cx.narrowed.get(f"{path_key(cx, e.value)}{RAISED}")
    if not isinstance(tested, LitT) or len(tested.values) > 1:
        return
    name = str(tested.values[0])
    thrown = name in cx.module.thrown.bases and name in cx.classes
    if thrown and (e.attr in cx.classes[name].fields or method_named(cx, ClassT(name), e.attr) is not None):
        cx.tested_objects.add(e.value)


ONCE_SET = ("errno", "strerror", "filename", "code", "__cause__", "__context__")


def exception_attribute(cx: FnCtxt, e: ast.Attribute, base: Type) -> Type:
    kept = library_attribute(cx, e)
    if kept is not None:
        return kept
    found = ATTRIBUTES.get(e.attr)
    if found is None or never_one_of(cx, e.value, OWNERS.get(e.attr, ())):
        raise error_at(
            e,
            Code.UNRESOLVED_ATTRIBUTE,
            "an exception has `args`, `__notes__`, `__cause__`, `__context__` and `__suppress_context__`, an "
            "`OSError` has `errno`, `strerror` and `filename`, a `UnicodeDecodeError` or `UnicodeEncodeError` has "
            "`start`, `end`, `reason` and `encoding`, a `SystemExit` has `code`, and an `ExceptionGroup` "
            f"has `message` and `exceptions`; this one has no `{e.attr}`",
        )
    if e.attr == "args":
        reject_args(cx, e, base)
    cx.enter.expr(cx, e.value, EXCEPTION, Mode.READ)
    return narrowed_type(cx, e, found) if e.attr in ONCE_SET else found


def maybe_exception(cx: FnCtxt, e: ast.expr, t: Type, expected: Type | None, use: Mode) -> Type | None:
    thrown = isinstance(t, OptT) and isinstance(t.inner, ClassT) and t.inner.name in cx.module.thrown.bases
    if not thrown or expected != OptT(EXCEPTION) or path_key(cx, e) is None:
        return None
    first, second = cx.bindings.copied(e), cx.bindings.copied(e)
    made = placed(ast.IfExp(is_present(first, e), second, placed(ast.Constant(None), e)), e)
    cx.enter.expr(cx, made, expected, use)
    cx.types[e] = expected
    return rewrite_as(cx, e, Rewrite(made))


def exception_conversion(cx: FnCtxt, e: ast.expr, t: Type, expected: Type | None, use: Mode) -> Type | None:
    if isinstance(t, OptT) and use is not Mode.INOUT:
        return maybe_exception(cx, e, t, expected, use)
    if present(expected) != EXCEPTION or use is Mode.INOUT or not isinstance(t, ClassT):
        return None
    if t.name not in cx.module.thrown.bases:
        return None
    fresh = isinstance(e, ast.Call) and e not in cx.lookups
    given = use is Mode.OWN and (names_owner(cx, e) or finalized(cx, t))
    made = Intrinsic.EXC_MADE if fresh or given else Intrinsic.EXC_OF
    held = caught_object(cx, e)
    if held and use is Mode.OWN and isinstance(e, ast.Name):
        cx.handed.setdefault(cx.bindings.key(e), []).append(e)
    cx.json_calls[e] = Intrinsic.EXC_HELD if held else made
    cx.value_reads[e] = EXCEPTION
    if isinstance(expected, OptT):
        cx.wraps[e] = expected
    return expected


def names_owner(cx: FnCtxt, e: ast.expr) -> bool:
    var = named_variable(cx, e)
    return var is not None and var.kind in (Kind.LOCAL, Kind.OWN)


def finalized(cx: FnCtxt, t: Type) -> bool:
    return runs_user_code(cx.funcs, cx.classes, t, ("__del__",))


def kept_cause(cx: FnCtxt, cause: ast.expr) -> None:
    copied = cx.json_calls.get(cause) is Intrinsic.EXC_OF and cause not in cx.lookups
    if copied and finalized(cx, cx.types[cause]):
        cx.json_calls[cause] = Intrinsic.EXC_MADE


def exception_test(cx: FnCtxt, e: ast.Call, tested: ast.Name) -> bool:
    if e.keywords or len(e.args) != 2 or not names_exception(cx, tested.id):
        return False
    t = cx.enter.expr(cx, e.args[0], None, Mode.READ)
    if EXCEPTION not in (t, t.inner if isinstance(t, OptT) else None):
        return False
    cx.calls[e] = InstanceOf(tested.id, optional=isinstance(t, OptT))
    key = path_key(cx, e.args[0])
    held = {} if key is None else {f"{key}{RAISED}": LitT("str", (tested.id,))}
    shown = {key: EXCEPTION} if key is not None and isinstance(t, OptT) else {}
    cx.instance_tests[e] = ({**held, **shown}, {})
    return True


def reject_exception_compare(cx: FnCtxt, e: ast.Compare, t: Type) -> None:
    if t == EXCEPTION:
        raise error_at(
            e,
            Code.UNSUPPORTED_OPERATOR,
            f"exceptions compare by identity in CPython, and {show(t)} values here are copies",
            help_only("compare `type(e).__name__` or `str(e)`"),
        )
    if not is_none(e.left) and not is_none(e.comparators[0]) and compares_exceptions(cx, t):
        raise error_at(
            e,
            Code.UNSUPPORTED_OPERATOR,
            f"exceptions compare by identity in CPython, and those that {show(t)} values hold are copies here",
            help_only("compare `str(e)` of each, or leave the field out with `field(compare=False)`"),
        )


def compares_exceptions(cx: FnCtxt, t: Type) -> bool:
    work, seen = [t], set[str]()
    while work:
        t = work.pop()
        if t == EXCEPTION:
            return True
        work += [] if isinstance(t, BoxFnT) else components(t)
        names = family(cx.classes, t) if isinstance(t, ClassT | DynT) else []
        for name in [n for n in names if n not in seen and generated_from_fields(cx.funcs, n, "eq")]:
            seen.add(name)
            held = cx.classes[name]
            work += [held.fields[f] for f in held.fields if held.by_fields and f not in held.uncompared]
    return False


def caught_object(cx: FnCtxt, e: ast.expr) -> bool:
    var = named_variable(cx, e)
    assert not isinstance(e, ast.Name) or var is None or var.type is not None
    if var is None or not isinstance(var.type, ClassT):
        return False
    return cx.bindings.caught_by(e) is not None
