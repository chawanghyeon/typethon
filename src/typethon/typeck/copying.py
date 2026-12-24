import ast
from collections.abc import Iterable

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, Fix, error_at, help_only, import_fix, replaced
from typethon.middle.program import Intrinsic, Rewrite
from typethon.middle.special import reached_types, runs_user_code
from typethon.middle.types import (
    BFILE,
    COPY_RAISES,
    FILE,
    JSONV,
    STR,
    ClassT,
    DictT,
    ListT,
    Mode,
    SetT,
    TaskT,
    Type,
    copy_call,
    is_copy,
    shared_items,
    show,
)
from typethon.syntax.astutil import source_text
from typethon.syntax.expressions import takes_slice
from typethon.typeck.any_conversions import freeze
from typethon.typeck.arguments import typed_arguments
from typethon.typeck.method_calls import operator_call, rewrite_as
from typethon.typeck.state import FnCtxt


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
