import ast
from collections.abc import Iterable

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, Fix, error_at, help_only, import_fix, replaced
from typethon.middle.program import Intrinsic, Rewrite
from typethon.middle.special import runs_user_code, uncopied
from typethon.middle.types import (
    JSONV,
    STR,
    ClassT,
    DictT,
    DynT,
    ListT,
    Mode,
    OptT,
    SetT,
    Type,
    UnionT,
    components,
    copy_call,
    is_copy,
    shared_items,
    shares,
    show,
)
from typethon.syntax.astutil import source_text
from typethon.syntax.expressions import takes_slice
from typethon.typeck.any_conversions import freeze
from typethon.typeck.arguments import typed_arguments
from typethon.typeck.lineage import lineage
from typethon.typeck.method_calls import operator_call, rewrite_as
from typethon.typeck.state import FnCtxt

COPIES = ("copy", "deepcopy")


def copied(cx: FnCtxt, e: ast.Call, f: ast.Attribute) -> Type:
    if not cx.copy_module and f.lineno > 0:
        raise error_at(f, Code.MISSING_IMPORT, f"`copy.{f.attr}` is used without `import copy`", import_fix("copy"))
    if f.attr not in COPIES:
        raise error_at(
            f,
            Code.UNRESOLVED_IMPORT,
            f"`copy.{f.attr}` is not supported",
            Fix("use `copy.deepcopy`", Applicability.UNSAFE, (replaced(f, "copy.deepcopy"),)),
        )
    freeze_slices(cx, e.args)
    (t,) = typed_arguments(cx, e, [(None, Mode.READ)], f"`copy.{f.attr}`")
    require_owned_copy(cx, e, e, e.args[0], t)
    require_copied_whole(cx, e, t)
    if f.attr == "copy":
        require_unshared(e, t, shallow_items(cx, t))
    if t == JSONV:
        return rewrite_as(cx, e, Rewrite(operator_call(cx, e, "$own_copy", [e.args[0]], t)[0]))
    cx.calls[e] = Intrinsic.DEEPCOPY if f.attr == "deepcopy" and f.lineno > 0 else Intrinsic.SHALLOW_COPY
    return t


def shallow_items(cx: FnCtxt, t: Type) -> list[Type]:
    if isinstance(t, OptT | UnionT):
        return [item for part in components(t) for item in shallow_items(cx, part)]
    if not isinstance(t, ClassT | DynT) or t.name not in cx.classes:
        return shared_items(t)
    kinds = [t.name] if isinstance(t, ClassT) else [name for name in cx.classes if t.name in lineage(cx, name)]
    return [field for name in kinds for field in cx.classes[name].fields.values() if shares(field)]


def require_unshared(e: ast.Call, t: Type, shared: list[Type]) -> None:
    if shared or t == JSONV:
        fix = copy_fix(e, f"copy.deepcopy({source_text(e.args[0])})")
        raise error_at(e, Code.SHARED_REFERENCE, f"`copy.copy` copies only the outer {show(t)} in CPython", fix)


def freeze_slices(cx: FnCtxt, values: Iterable[ast.expr]) -> None:
    for value in values:
        if isinstance(value, ast.IfExp):
            freeze_slices(cx, (value.body, value.orelse))
        elif takes_slice(value):
            freeze(cx, value)
            freeze_slices(cx, (value.value,))


def require_owned_copy(cx: FnCtxt, node: ast.AST, call: ast.Call, value: ast.expr, t: Type) -> None:
    if is_copy(t) and not cx.current().type_args:
        text = source_text(value)
        fix = Fix(f"use `{text}` itself", Applicability.UNSAFE, (replaced(call, text),))
        raise error_at(node, Code.INVALID_COPY, f"{show(t)} values are copied automatically", fix)


def require_copied_whole(cx: FnCtxt, node: ast.AST, t: Type) -> None:
    outcome = uncopied(cx.funcs, cx.classes, cx.libraries.class_rules, t)
    if outcome:
        advice = help_only("pass the object itself to the code that needs it")
        raise error_at(node, Code.INVALID_COPY, f"copying {show(t)} {outcome}", advice)


def copy_fix(call: ast.expr, hint: str) -> Fix:
    needs = (("copy", ""),) if hint.startswith("copy.") else ()
    return Fix(f"use `{hint}`", Applicability.UNSAFE, (replaced(call, hint),), needs)


def copied_value(cx: FnCtxt, e: ast.expr, t: Type) -> Fix | None:
    finalized = runs_user_code(cx.funcs, cx.classes, t, ("__del__",))
    if finalized or uncopied(cx.funcs, cx.classes, cx.libraries.class_rules, t):
        return None
    text = source_text(e)
    apart = isinstance(e, ast.Await | ast.IfExp) and copy_call(t, text).startswith(text)
    return copy_fix(e, copy_call(t, f"({text})" if apart else text))


def check_shallow_copy(call: ast.Call, f: ast.Attribute, t: Type) -> None:
    fix = copy_fix(call, copy_call(t, source_text(f.value)))
    if t == STR:
        raise error_at(f, Code.INVALID_COPY, "a str has no `.copy()` in CPython", fix)
    if not isinstance(t, ListT | DictT | SetT):
        raise error_at(f, Code.INVALID_COPY, f"{show(t)} has no `.copy()` in CPython", fix)
    if shared_items(t):
        raise error_at(f, Code.SHARED_REFERENCE, f"`.copy()` copies only the outer {show(t)} in CPython", fix)
