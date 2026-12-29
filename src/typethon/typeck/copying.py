import ast
from collections.abc import Iterable
from dataclasses import replace

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    Applicability,
    CompileError,
    Fix,
    error_at,
    help_only,
    import_fix,
    inserted,
    of_file,
    replaced,
    span_of,
)
from typethon.middle.function_names import INIT
from typethon.middle.intrinsic import Intrinsic
from typethon.middle.program import Rewrite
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
from typethon.syntax.astutil import operand_text, source_text
from typethon.syntax.expressions import access_path, takes_slice
from typethon.syntax.unconditional import owner_before
from typethon.typeck.any_conversions import freeze
from typethon.typeck.arguments import typed_arguments
from typethon.typeck.lineage import lineage, made_by_library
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
        fix = replace(copy_fix(e, f"copy.deepcopy({source_text(e.args[0])})"), copies=tuple(shared) or (t,))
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
        fix = Fix(f"use `{text}` itself", Applicability.UNSAFE, (replaced(call, operand_text(value)),))
        raise error_at(node, Code.INVALID_COPY, f"{show(t)} values are copied automatically", fix)


def require_copied_whole(cx: FnCtxt, node: ast.AST, t: Type) -> None:
    outcome = uncopied(cx.funcs, cx.classes, cx.libraries.class_rules, t)
    if outcome:
        advice = help_only("pass the object itself to the code that needs it")
        raise error_at(node, Code.INVALID_COPY, f"copying {show(t)} {outcome}", advice)


def copy_fix(call: ast.expr, hint: str) -> Fix:
    needs = (("copy", ""),) if hint.startswith("copy.") else ()
    return Fix(f"use `{hint}`", Applicability.UNSAFE, (replaced(call, hint),), needs)


def copied_text(e: ast.expr, t: Type) -> str:
    text = copy_call(t, source_text(e))
    return copy_call(t, operand_text(e)) if text.endswith(".copy()") else text


def owner_first(cx: FnCtxt, e: ast.expr) -> Fix | None:
    owner = access_path(e.func.value)[0] if isinstance(e, ast.Call) and isinstance(e.func, ast.Attribute) else None
    if not isinstance(owner, ast.Call) or owner in cx.lookups or cx.current().name == INIT:
        return None
    found = owner_before(cx.errors.text_at(e), e, owner)
    if found is None:
        return None
    held, name, line = found
    message = f"give it a name on the line before: `{line.strip()}`"
    return Fix(
        message, Applicability.SAFE, (of_file(inserted(held.lineno, line), span_of(e).file), replaced(owner, name))
    )


def copied_value(cx: FnCtxt, e: ast.expr, t: Type) -> Fix | None:
    finalized = runs_user_code(cx.funcs, cx.classes, t, ("__del__",))
    if finalized or uncopied(cx.funcs, cx.classes, cx.libraries.class_rules, t):
        return None
    return replace(copy_fix(e, copied_text(e, t)), copies=(t,))


def outer_copy(call: ast.Call, f: ast.Attribute, t: Type, shared: list[Type]) -> CompileError:
    fix = replace(copy_fix(call, copied_text(f.value, t)), copies=tuple(shared))
    return error_at(f, Code.SHARED_REFERENCE, f"`.copy()` copies only the outer {show(t)} in CPython", fix)


def require_own_items(cx: FnCtxt, call: ast.Call, f: ast.Attribute, t: Type) -> None:
    if f.attr != "copy" or not isinstance(t, ClassT) or not made_by_library(cx, t.name):
        return
    shared = [item for held in cx.classes[t.name].fields.values() for item in shared_items(held)]
    if shared:
        raise outer_copy(call, f, t, shared)


def check_shallow_copy(cx: FnCtxt, call: ast.Call, f: ast.Attribute, t: Type) -> None:
    fix = copy_fix(call, copied_text(f.value, t))
    if t == STR:
        raise error_at(f, Code.INVALID_COPY, "a str has no `.copy()` in CPython", fix)
    if isinstance(t, ClassT) and t.name in cx.classes and cx.classes[t.name].node.lineno < 1:
        raise error_at(f, Code.INVALID_COPY, f"the {show(t)} of typethon has no `.copy()`", fix)
    if not isinstance(t, ListT | DictT | SetT):
        raise error_at(f, Code.INVALID_COPY, f"{show(t)} has no `.copy()` in CPython", fix)
    if shared_items(t):
        raise outer_copy(call, f, t, shared_items(t))
