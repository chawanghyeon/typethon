import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, CompileError, Fix, error_at, help_only, replaced
from typethon.middle.library import QUALIFIER, Distinct
from typethon.middle.program import Func
from typethon.middle.types import (
    JSONV,
    EitherT,
    Mode,
    NewT,
    SetT,
    Type,
    components,
    members_of,
    misfit,
    present,
    refinements,
    show,
)
from typethon.syntax.astutil import source_text
from typethon.syntax.calls import sole_argument
from typethon.syntax.expressions import display_items, is_not, leaves, named, same_expression
from typethon.syntax.new_nodes import called, loaded
from typethon.syntax.statements import assigned_target
from typethon.syntax.walk import parents_in
from typethon.typeck.arguments import rewritten_call
from typethon.typeck.constant_tests import without_test
from typethon.typeck.state import FnCtxt


def distinct_of(cx: FnCtxt, t: Type) -> Distinct | None:
    if isinstance(t, EitherT):
        kind = cx.libraries.distinct_named(t.covers)
        return None if kind is None else kind.either
    return cx.libraries.distinct_named(t.label) if isinstance(t, NewT) else None


def named_here(cx: FnCtxt, t: Type) -> Type:
    kind = distinct_of(cx, t)
    if kind is None:
        return t
    label = next(name for name in cx.new_types if cx.libraries.distinct_named(name) is kind)
    return NewT(kind.base.name, label, kind.twin)


def nested_pairs(got: Type, want: Type) -> list[tuple[Type, Type]]:
    held = list(zip(components(got), components(want), strict=False)) if got == want else []
    return [(got, want), *(pair for a, b in held for pair in nested_pairs(a, b))]


def read_as_base(cx: FnCtxt, args: list[ast.expr]) -> None:
    cx.as_base.update(args)
    for leaf in (leaf for a in args for leaf in leaves(a)):
        cx.as_base.add(leaf)
        read_as_base(cx, display_items(leaf) or [])


def outside_any(cx: FnCtxt, e: ast.expr, t: Type) -> CompileError | None:
    kind = distinct_of(cx, t)
    if kind is None:
        held = [outside_any(cx, e, part) for part in components(t)]
        return next((error for error in held if error is not None), None)
    text = f"str({source_text(e)})"
    whole = present(cx.types[e]) is t
    fix = Fix(f"write `{text}`", Applicability.UNSAFE, (replaced(e, text),)) if whole else help_only("give its text")
    message = f"an `Any` holds a JSON value, and a `{kind.name}` is not one"
    return error_at(e, Code.INVALID_ASSIGNMENT, message, fix)


def kept_apart(cx: FnCtxt, e: ast.expr, t: Type, expected: Type | None) -> None:
    slot = present(expected)
    refused = outside_any(cx, e, t) if slot == JSONV and vars(e).get("lineno", 0) > 0 else None
    if refused is not None:
        raise refused
    want = next((m for m in ([] if slot is None else members_of(slot)) if m == t), None)
    if want is None or vars(e).get("lineno", 0) < 1 or e in cx.as_base:
        return
    for got, wanted in nested_pairs(t, want):
        kind, other = distinct_of(cx, got), distinct_of(cx, wanted)
        if show(got) == show(wanted) or isinstance(wanted, EitherT) or (kind is None and (other is None or t is got)):
            continue
        if kind is not None and other is not None:
            raise made_apart(e, kind, other, whole=t is got)
        raise apart(e, t, want, got if t is got else None)


def require_fit(cx: FnCtxt, e: ast.expr, t: Type, expected: Type | None, use: Mode) -> None:
    want = misfit(e, t, expected, use)
    if want is None or vars(e).get("lineno", 0) < 1 or e in cx.as_base or e in cx.hinted:
        return
    advice = help_only(f"take {show(t)} there, or give it a value made as {show(want)}, whose parts are checked")
    if use is Mode.INOUT:
        advice = help_only(f"declare the variable {show(want)}, as the call may store any value of that type in it")
    raise error_at(e, Code.INVALID_ASSIGNMENT, f"this is {show(t)}, which does not fit {show(want)}", advice)


def read_beside(cx: FnCtxt, left: Type, right: ast.expr) -> None:
    if isinstance(left, SetT) and refinements(left):
        cx.hinted.add(right)


def apart(e: ast.expr, t: Type, want: Type, whole: Type | None) -> CompileError:
    text = f"str({source_text(e)})"
    fix = Fix(f"write `{text}`", Applicability.UNSAFE, (replaced(e, text),))
    advice = fix if whole is not None else help_only(f"make a {show(want)}, and convert each item")
    return error_at(e, Code.INVALID_ASSIGNMENT, f"{show(t)} is not a {show(want)} in CPython", advice)


def own_types(one: str, other: str) -> str:
    return f"typethon keeps a `{one}` and a `{other}` as types of their own"


def made_apart(e: ast.expr, kind: Distinct, other: Distinct, *, whole: bool) -> CompileError:
    text = f"{other.name}({source_text(e)})"
    fix = Fix(f"write `{text}`", Applicability.UNSAFE, (replaced(e, text),))
    advice = fix if whole else help_only("convert each item")
    return error_at(e, Code.INVALID_ASSIGNMENT, own_types(kind.name, other.name), advice)


def distinct_function(cx: FnCtxt, t: Type, name: str) -> Func | None:
    assert isinstance(t, NewT)
    return cx.funcs.get(f"{t.label}{QUALIFIER}{name}")


def made_first(kind: Distinct, value: ast.expr) -> Fix:
    made = kind.name.rpartition(" ")[2]
    text = f"path = {made}({source_text(value)})"
    return help_only(f"make it a `{made}` first, as `{text}`, which leaves a `{made}` as it is")


def lacks(f: ast.Attribute, kind: Distinct, t: Type, what: str, value: ast.expr) -> CompileError:
    message = kind.refused.get(f.attr, f"typethon's `{kind.name}` has no {what} `{f.attr}`")
    return error_at(f, Code.UNRESOLVED_ATTRIBUTE, message, made_first(kind, value) if isinstance(t, EitherT) else None)


def stored_by(block: list[ast.stmt], value: ast.expr) -> ast.expr | None:
    only = block[0] if len(block) == 1 else None
    target = assigned_target(only) if isinstance(only, ast.Assign) else None
    same = target is not None and same_expression(target, value)
    return only.value if same and isinstance(only, ast.Assign) else value if not block else None


def converting(held: ast.AST | None, value: ast.expr, made: tuple[str, ...]) -> bool | None:
    sides: list[ast.expr | None] = [None, None]
    if isinstance(held, ast.IfExp):
        sides = [held.body, held.orelse]
    elif isinstance(held, ast.If):
        sides = [stored_by(held.body, value), stored_by(held.orelse, value)]
    for answer, (side, other) in zip((True, False), (sides, sides[::-1]), strict=True):
        given = sole_argument(side) if isinstance(side, ast.Call) and named(side.func, made) else None
        if given is not None and other is not None and all(same_expression(e, value) for e in (given, other)):
            return answer
    return None


def untold(cx: FnCtxt, e: ast.expr, value: ast.expr, t: EitherT, fix: Fix | None = None) -> CompileError:
    kind = distinct_of(cx, t)
    assert kind is not None
    message = f"typethon keeps a `{t.label}` as its text, so no test tells which of the two it was"
    return error_at(e, Code.INVALID_ARGUMENT_TYPE, message, fix or made_first(kind, value))


def undecided(cx: FnCtxt, e: ast.Call, t: EitherT) -> CompileError:
    value, parents = e.args[0], parents_in(cx.current().node)
    held, turned = parents.get(e), False
    while isinstance(held, ast.expr) and is_not(held):
        held, turned = parents.get(held), not turned
    answer = converting(held, value, (t.name, t.covers))
    fix = help_only("") if answer is None else without_test(cx, e, answer is not turned)
    said = f"leave out `{source_text(e)}`, as the conversion takes both"
    return untold(cx, e, value, t, Fix(said, Applicability.SAFE, fix.edits) if fix.edits else None)


def distinct_classes(cx: FnCtxt, e: ast.Call, t: Type, names: list[str]) -> list[str]:
    member = next((m for m in members_of(present(t) or t) if distinct_of(cx, m) is not None), None)
    if not isinstance(member, NewT):
        return names
    label = member.covers if isinstance(member, EitherT) else member.label
    other = next((name for name in names if name != label and cx.libraries.distinct_named(name) is not None), None)
    if other is not None:
        message = own_types(label, other)
        raise error_at(e, Code.INVALID_ARGUMENT_TYPE, message, help_only(f"test `{label}`"))
    asked = {name for name in names if name in (member.name, label)}
    if isinstance(member, EitherT) and len(asked) == 1:
        raise undecided(cx, e, member)
    if not isinstance(member, EitherT) and member.name in asked:
        message = f"a `{label}` is not a `{member.name}` in CPython"
        raise error_at(e, Code.INVALID_ARGUMENT_TYPE, message, help_only(f"test `{label}`"))
    return list(dict.fromkeys(member.name if name in asked else name for name in names))


def distinct_attribute(cx: FnCtxt, e: ast.Attribute, base: Type, kind: Distinct) -> Type | None:
    if not isinstance(e.ctx, ast.Load):
        return None
    callee = distinct_function(cx, base, e.attr) if e.attr in kind.properties else None
    if callee is None:
        raise lacks(e, kind, base, "attribute", e.value)
    return rewritten_call(cx, e, called(callee.name, [e.value], e))


def distinct_method(cx: FnCtxt, e: ast.Call, f: ast.Attribute, recv: Type, kind: Distinct) -> Type:
    name = f.attr
    if name in kind.properties:
        raise error_at(e, Code.INVALID_CALL, f"`{name}` is a property of a `{kind.name}`, read without `()`")
    callee = None if name in kind.hidden or name in kind.refused else distinct_function(cx, recv, name)
    if callee is None:
        raise lacks(f, kind, recv, "method", f.value)
    e.func = loaded(callee.name, f)
    e.args = [f.value, *e.args]
    if callee.name in cx.libraries.variants:
        return cx.enter.call(cx, e)
    return cx.enter.invoke(cx, e, callee, callee.params, f"`{name}`")


def distinct_operator(cx: FnCtxt, e: ast.BinOp, left: Type) -> Type | None:
    kind = distinct_of(cx, left)
    name = None if kind is None else kind.operators.get(type(e.op))
    if name is None:
        return None
    callee = distinct_function(cx, left, name)
    assert callee is not None
    return rewritten_call(cx, e, called(callee.name, [e.left, e.right], e))


def distinct_comparison(cx: FnCtxt, left: Type, right: Type, e: ast.Compare) -> None:
    kinds = (distinct_of(cx, left), distinct_of(cx, right))
    kind = kinds[0] or kinds[1]
    if kind is None or None not in kinds or left != right or not kind.unequal:
        return
    message = f"a `{kind.name}` is never equal to a `{kind.base.name}` in CPython"
    raise error_at(e, Code.UNSUPPORTED_OPERATOR, message, help_only(kind.unequal))
