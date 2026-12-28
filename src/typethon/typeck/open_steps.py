import ast
from dataclasses import replace

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, Fix, error_at, help_only, written_after, written_before
from typethon.lowering.choices import CHOSEN
from typethon.middle.library import Known, Told
from typethon.middle.natives import PREFIX
from typethon.middle.types import BOOL, NONE, Mode, OpaqueT, Type, or_none, show
from typethon.syntax.astutil import placed, source_text, tree_text
from typethon.syntax.calls import called_name, calls_hidden
from typethon.syntax.expressions import access_path
from typethon.syntax.new_nodes import called, constants_at, loaded
from typethon.syntax.rebinding import end, path_to, start
from typethon.syntax.statements import assigned_value, caught_classes
from typethon.typeck.mixed_displays import FUNCTIONS, annotated
from typethon.typeck.open_objects import holds_open, is_open
from typethon.typeck.state import FnCtxt, written_as
from typethon.typeck.variables import visible

KEPT = (
    "go on in the same expression, give the result a type that typethon has, as `n: int = ...`, or do this in a "
    "Python file and take the numbers and texts from it"
)
WRONG = "write the type that it gives, or convert the value"


def told_of(cx: FnCtxt, e: ast.expr) -> Told | None:
    values = cx.module.values
    return cx.libraries.told(e, Known(lambda name: assigned_value(values[name]) if name in values else None, cx.types))


def refuse_wrong(cx: FnCtxt, e: ast.expr, t: Type) -> None:
    told = None if t == NONE else told_of(cx, e)
    if told is None or told.allows(t):
        return
    text, wanted = source_text(e), show(t)
    around = (written_before(e, f"{wanted}("), written_after(e, ")"))
    fix = Fix(f"write `{wanted}({text})`", Applicability.UNSAFE, around) if told.converts(t) else help_only(WRONG)
    message = f"`{text}` gives `{told.text}`, as its package declares it, and `{wanted}` is expected here"
    raise error_at(e, Code.MISMATCHED_TYPES, message, fix)


def as_told(cx: FnCtxt, e: ast.expr) -> Fix:
    told = told_of(cx, e)
    if told is None or told.type is None:
        return help_only(KEPT)
    path, written = path_to(ast.parse(cx.errors.text_at(e)), start(e)), show(told.type)
    held = path[-1].stmt if path else None
    scope = next((step.parent for step in reversed(path) if isinstance(step.parent, FUNCTIONS)), None)
    if (
        isinstance(held, ast.Assign)
        and scope is not None
        and (start(held.value), end(held.value)) == (start(e), end(e))
    ):
        edit = annotated(held, scope, written)
        if edit is not None:
            place = f"{tree_text(held.targets[0])}{edit.content}"
            return Fix(f"annotate `{place}`, the type its package declares", Applicability.SAFE, (edit,))
    return help_only(f"its package declares `{written}`: keep it in a variable first, as `n: {written} = ...`")


def refuse_kept(cx: FnCtxt, e: ast.expr, t: Type, use: Mode) -> None:
    hidden = isinstance(e, ast.Call) and calls_hidden(e, PREFIX)
    if use is Mode.OWN and holds_open(t) and e not in cx.discarded and not hidden:
        message = "an object of a Python package cannot be kept, passed or returned"
        raise error_at(e, Code.PACKAGE_OBJECT, message, as_told(cx, e) if is_open(t) else help_only(KEPT))


def open_step(cx: FnCtxt, e: ast.expr, step: str, base: Type, given: ast.Call) -> Type:
    assert isinstance(base, OpaqueT)
    given.func = loaded(f"{PREFIX}{base.rules.open}_{step}", e)
    made = written_as(cx, e, given, None if e in cx.hinted else cx.hints.get(e))
    if not is_open(made):
        refuse_wrong(cx, e, made)
    return made


def call_open(cx: FnCtxt, e: ast.Call, base: Type) -> Type:
    f = e.func
    given = [*e.args, *(k.value for k in e.keywords)]
    if isinstance(f, ast.Attribute) and all(isinstance(a, ast.Constant | ast.Name) for a in given):
        args = [*constants_at([f.attr], f), f.value, *e.args]
        return open_step(cx, e, "method", base, placed(ast.Call(f, args, e.keywords), e))
    return open_step(cx, e, "call", base, placed(ast.Call(f, [f, *e.args], e.keywords), e))


def open_part(cx: FnCtxt, e: ast.Attribute | ast.Subscript, base: Type, expected: Type | None) -> Type:
    cx.hints[e] = expected
    if isinstance(e, ast.Subscript):
        return open_step(cx, e, "item", base, called("", [e.value, e.slice], e))
    return open_step(cx, e, "attribute", base, called("", [*constants_at([e.attr], e), e.value], e))


def open_await(cx: FnCtxt, e: ast.Await, expected: Type | None) -> Type | None:
    base = leads_open(cx, e.value)
    if not isinstance(base, OpaqueT):
        return None
    name = f"{PREFIX}{base.rules.open}_started"
    if isinstance(e.value, ast.Call) and called_name(e.value) == name:
        return None
    cx.hints[e] = expected
    started = called(name, [e.value], e)
    return open_step(cx, e, "awaited", base, called("", [placed(ast.Await(started), e)], e))


def refuse_started(cx: FnCtxt, e: ast.expr, what: str) -> None:
    if leads_open(cx, e) is None:
        return
    text = source_text(e)
    limited = f", or put `await {text}` in an `async with asyncio.timeout(...):`" if "wait_for" in what else ""
    raise error_at(
        e,
        Code.PACKAGE_OBJECT,
        f"{what} takes a coroutine of this module, and a Python package makes this one",
        help_only(f"write an `async def` that awaits `{text}`, and pass a call of it{limited}"),
    )


def refuse_chained(cx: FnCtxt, sides: list[ast.expr]) -> None:
    held = next((side for side in sides if leads_open(cx, side) is not None), None)
    if held is not None:
        raise error_at(
            held,
            Code.PACKAGE_OBJECT,
            "a chained comparison cannot hold an object of a Python package",
            help_only(f"compare a typed value, kept before: `value: TYPE = {source_text(held)}`"),
        )


def open_operator(cx: FnCtxt, e: ast.expr, op: ast.AST, sides: list[ast.expr], types: list[Type]) -> Type | None:
    base = next(filter(is_open, types), None)
    return None if base is None else open_step(cx, e, type(op).__name__, base, called("", sides, e))


def refuse_one_open(e: ast.IfExp, body: Type, orelse: Type) -> None:
    if holds_open(body) != holds_open(orelse):
        kept = "give the whole expression a type that typethon has, as `s: str = ...`, or test with an `if` statement"
        message = "one branch gives an object of a Python package and the other does not"
        raise error_at(e, Code.PACKAGE_OBJECT, message, help_only(kept))


def leads_open(cx: FnCtxt, e: ast.expr) -> Type | None:
    if isinstance(e, ast.BinOp):
        return leads_open(cx, e.left) or leads_open(cx, e.right)
    if isinstance(e, ast.Attribute | ast.Subscript | ast.Await):
        return leads_open(cx, e.value)
    if isinstance(e, ast.Call):
        return cx.libraries.type_outside(e) or leads_open(cx, e.func)
    held = visible(cx, e) if isinstance(e, ast.Name) else None
    return held.type if held is not None and is_open(held.type) else None


def chosen_left(e: ast.IfExp) -> ast.NamedExpr | None:
    last = e.test.values[-1] if isinstance(e.test, ast.BoolOp) else e.test
    return last if isinstance(last, ast.NamedExpr) and last.target.id.startswith(CHOSEN) else None


def reads_left(branch: ast.expr, left: ast.NamedExpr | None) -> bool:
    return left is not None and isinstance(branch, ast.Name) and branch.id == left.target.id


def gives_open(cx: FnCtxt, e: ast.expr) -> Type | None:
    if not isinstance(e, ast.IfExp):
        return leads_open(cx, e)
    left = chosen_left(e)
    parts = [left.value if left is not None and reads_left(part, left) else part for part in (e.body, e.orelse)]
    found = [gives_open(cx, part) for part in parts]
    return None if None in found else found[0]


def tell_choices(cx: FnCtxt, e: ast.expr, expected: Type | None) -> None:
    if not isinstance(e, ast.IfExp) or expected is None:
        return
    hold_left(cx, e, expected)
    for branch in (e.body, e.orelse):
        tell_choices(cx, branch, expected)


def hold_left(cx: FnCtxt, e: ast.IfExp, expected: Type) -> None:
    left = chosen_left(e)
    if left is None:
        if isinstance(e.test, ast.NamedExpr) and leads_open(cx, e.test.value) is not None:
            cx.hints[e.test] = or_none(expected)
        return
    base = gives_open(cx, left.value)
    if not isinstance(base, OpaqueT):
        return
    name = f"{PREFIX}{base.rules.open}_held"
    if called_name(left.value) != name:
        left.value = called(name, [left.value], left.value)


def give_left(cx: FnCtxt, e: ast.IfExp, expected: Type) -> None:
    left = chosen_left(e)
    base = None if left is None else cx.types.get(left)
    if left is None or not isinstance(base, OpaqueT) or not is_open(base):
        return
    name = f"{PREFIX}{base.rules.open}_chosen"
    if reads_left(e.body, left):
        assert isinstance(left.value, ast.Call)
        refuse_wrong(cx, left.value.args[0], or_none(expected))
        e.body = called(name, [e.body], e.body)
    elif reads_left(e.orelse, left):
        e.orelse = called(name, [e.orelse], e.orelse)


def open_compare(cx: FnCtxt, e: ast.Compare) -> Type | None:
    op, sides = e.ops[0], [e.left, e.comparators[0]]
    if isinstance(op, ast.In | ast.NotIn | ast.Is | ast.IsNot):
        cx.hints[e] = BOOL
    plain = {ast.NotIn: ast.In(), ast.IsNot: ast.Is()}.get(type(op), op)
    found = open_operator(cx, e, plain, sides, [t for side in sides if (t := leads_open(cx, side)) is not None])
    if found is not None and plain is not op:
        cx.rewrites[e] = replace(cx.rewrites[e], negate=True)
    return found


def opened_root(cx: FnCtxt, e: ast.expr) -> tuple[ast.expr, Type] | None:
    root, *steps = access_path(e)
    held = visible(cx, root) if isinstance(root, ast.Name) else None
    dotted = all(isinstance(step, ast.Attribute) for step in steps)
    return (root, held.type) if held is not None and is_open(held.type) and dotted else None


def classes_outside(cx: FnCtxt, handler: ast.ExceptHandler) -> list[ast.expr]:
    found = [(e, held) for e in caught_classes(handler) if (held := opened_root(cx, e)) is not None]
    if found:
        base = found[0][1][1]
        assert isinstance(base, OpaqueT)
        paths = [".".join(step.attr for step in access_path(e) if isinstance(step, ast.Attribute)) for e, _ in found]
        words = [ast.Constant(path) for path in paths]
        test = called(f"{PREFIX}{base.rules.open}_caught", [*words, *(root for _, (root, _) in found)], handler)
        cx.enter.expr(cx, test, None, Mode.READ)
        cx.guards[handler] = test
    return [e for e, _ in found]
