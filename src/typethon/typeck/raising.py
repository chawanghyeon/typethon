import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, Fix, error_at, help_only, replaced
from typethon.middle.exceptions import ancestors
from typethon.middle.program import Var
from typethon.middle.types import (
    EXCEPTION,
    GROUPS,
    KEY_KINDS,
    STR,
    ClassT,
    DynT,
    Kind,
    Mode,
    OptT,
    hashable,
    required_type,
    show,
)
from typethon.syntax.astutil import source_text
from typethon.syntax.rebinding import start
from typethon.syntax.walk import walk
from typethon.typeck.blocks import block, narrowed_block
from typethon.typeck.conditions import merged
from typethon.typeck.copying import copied_value
from typethon.typeck.exception_groups import known_exception, misshapen_group
from typethon.typeck.exception_values import caught_object, kept_cause, message_types, not_a_message
from typethon.typeck.expressions import expr
from typethon.typeck.narrowing import kill_assigned, left_by, narrow
from typethon.typeck.none_asserts import held_help
from typethon.typeck.open_steps import classes_outside
from typethon.typeck.state import Ending, FnCtxt, Narrowed
from typethon.typeck.variables import check_name, named_variable
from typethon.validate.raised_names import caught, raised


def stmt_Try(cx: FnCtxt, s: ast.Try) -> None:
    kill_assigned(cx, s.body)
    last = s.finalbody or s.orelse
    ending = Ending(last, len(cx.exits) if last and s in cx.lowered.scopes else -1)
    cx.endings.append(ending)
    end = block(cx, s.body)
    cx.endings.pop()
    ends: list[Narrowed | None] = []
    for handler in s.handlers:
        cx.catches[handler] = tuple(caught(handler, classes_outside(cx, handler)))
        for name in cx.catches[handler]:
            known_exception(cx, handler.type or handler, name)
        if handler.name is not None:
            check_name(cx, handler.name, handler)
            cx.current().vars[cx.bindings.handlers[handler]] = caught_variable(cx, handler, handler.name)
        cx.handling += 1
        ends.append(block(cx, handler.body))
        cx.handling -= 1
        reject_shared_note(cx, handler)
    last_end = narrowed_block(cx, s.finalbody, {})
    done = after_ending(cx, s.orelse, end or {}, [] if s.finalbody else ending.states)
    ends.append(None if end is None else done)
    reached = [end for end in ends if end is not None]
    if reached and last_end is not None:
        narrow(cx, left_by(cx, s.finalbody, merged(cx, reached)) | last_end)


def after_ending(cx: FnCtxt, body: list[ast.stmt], end: Narrowed, left: list[Narrowed]) -> Narrowed | None:
    done = narrowed_block(cx, body, merged(cx, [end, *left]))
    return done if done is None or not left else left_by(cx, body, end) | done


def noted_late(handler: ast.ExceptHandler, notes: list[ast.Call], stored: list[ast.expr]) -> ast.Call | None:
    loops = [{*walk(n)} for n in walk(handler) if isinstance(n, ast.For | ast.While | ast.AsyncFor)]
    for note in notes:
        if any(start(e) < start(note) or any(e in loop and note in loop for loop in loops) for e in stored):
            return note
    return None


def reject_shared_note(cx: FnCtxt, handler: ast.ExceptHandler) -> None:
    if handler.name is None:
        return
    key = cx.bindings.handlers[handler]
    if key in cx.noted and cx.bindings.rebinds(handler):
        raise error_at(
            cx.noted[key][0],
            Code.SHARED_REFERENCE,
            f"`{handler.name}` is assigned or deleted in this handler, so it holds a copy of the exception, and a "
            "bare `raise` would not show the note, which CPython does",
            help_only(f"give the new value another name and leave `{handler.name}` as the caught exception"),
        )
    late = noted_late(handler, cx.noted.get(key, []), cx.handed.get(key, []))
    if late is not None:
        raise error_at(
            late,
            Code.SHARED_REFERENCE,
            f"`{handler.name}` is stored or passed on in this handler, and CPython would show the note there too, "
            "where typethon holds a copy that does not change",
            help_only(f"add the note before `{handler.name}` is stored or passed on, or store a new exception"),
        )


def caught_variable(cx: FnCtxt, handler: ast.ExceptHandler, name: str) -> Var:
    errors = cx.catches[handler]
    if len(errors) != 1 or errors[0] not in cx.module.thrown.bases:
        return Var(Kind.LOCAL, EXCEPTION, name)
    for sub, changed in cx.module.thrown.overrides.items():
        if errors[0] in ancestors(cx.exceptions[sub], cx.exceptions):
            raise error_at(
                handler,
                Code.UNSUPPORTED_SYNTAX,
                f"`{name}` may be a `{sub}`, whose `{changed}` typethon cannot call through `{errors[0]}` yet",
                help_only(f"catch `{sub}` in a handler of its own"),
            )
    return Var(Kind.BORROW, cx.libraries.object_type(errors[0]), name)


def raise_cause(cx: FnCtxt, s: ast.Raise, cause: ast.expr) -> None:
    if isinstance(cause, ast.Constant) and cause.value is None:
        cx.causes[s] = None
        return
    given = expr(cx, cause, OptT(EXCEPTION), Mode.READ)
    if given not in (EXCEPTION, OptT(EXCEPTION)):
        held = required_type(given)
        thrown = isinstance(held, ClassT | DynT) and held.name in cx.module.thrown.bases
        advice = f"keep it as an `Exception`: write `Exception` in place of `{show(held)}` where it is annotated"
        message = f"`from` takes an exception or `None`, got {show(given)}"
        raise error_at(cause, Code.INVALID_RAISE, message, help_only(advice) if thrown else None)
    kept_cause(cx, cause)
    cx.causes[s] = cause


def throws(cx: FnCtxt, s: ast.Raise, exc: ast.expr) -> bool:
    plain = exc.func if isinstance(exc, ast.Call) else exc
    if isinstance(plain, ast.Name) and named_variable(cx, plain) is None and plain.id not in cx.funcs:
        grouped = isinstance(exc, ast.Call) and plain.id in GROUPS
        if plain.id not in cx.module.thrown.bases and not grouped:
            return False
    t = expr(cx, exc, None, Mode.READ if isinstance(exc, ast.Attribute | ast.Subscript) else Mode.OWN)
    if t == EXCEPTION:
        cx.uses[exc] = Mode.READ
        return True
    if not isinstance(t, ClassT | DynT) or t.name not in cx.module.thrown.bases:
        raise error_at(exc, Code.INVALID_RAISE, f"`raise` takes an exception, got {show(t)}", held_help(cx, exc, t))
    if isinstance(exc, ast.Attribute | ast.Subscript):
        text = f"copy.deepcopy({source_text(exc)})"
        edit = Fix(f"raise `{text}`", Applicability.UNSAFE, (replaced(exc, text),), (("copy", ""),), copies=(t,))
        raise error_at(
            exc,
            Code.MOVE_OUT_OF_BORROW,
            f"`raise` takes the exception, and `{source_text(exc)}` stays in its owner; raise a copy",
            edit if copied_value(cx, exc, t) else help_only("raise a new exception with the same text"),
        )
    cx.thrown[s] = t.name
    return True


def stmt_Raise(cx: FnCtxt, s: ast.Raise) -> None:
    if s.exc is None:
        if not cx.handling:
            raise error_at(
                s,
                Code.INVALID_RAISE,
                "a bare `raise` re-raises the exception being handled, so it belongs inside `except`",
            )
        return
    if s.cause is not None:
        raise_cause(cx, s, s.cause)
    if not (raises_again(cx, s.exc) or throws(cx, s, s.exc)):
        raises_builtin(cx, s)


def raises_again(cx: FnCtxt, exc: ast.expr) -> bool:
    var = named_variable(cx, exc)
    if var is None or var.type != EXCEPTION:
        return caught_object(cx, exc)
    expr(cx, exc, None, Mode.READ)
    return True


def raises_builtin(cx: FnCtxt, s: ast.Raise) -> None:
    name, arg = cx.raises[s] = raised(s)
    known_exception(cx, s.exc or s, name)
    if name in GROUPS:
        raise misshapen_group(s.exc or s, name, Code.INVALID_RAISE)
    if arg is None:
        return
    if "KeyError" not in ancestors(name, cx.exceptions):
        given = expr(cx, arg, STR, Mode.READ)
        if given not in message_types(cx, name):
            raise not_a_message(cx, arg, given, name, Code.INVALID_RAISE)
        return
    t = expr(cx, arg, None, Mode.READ)
    if not hashable(t):
        raise error_at(arg, Code.INVALID_RAISE, f"a KeyError holds the missing key, an {KEY_KINDS}, not {show(t)}")
