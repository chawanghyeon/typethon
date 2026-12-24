import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, CompileError, Fix, error_at, help_only, replaced
from typethon.middle.program import Func, shown_name
from typethon.middle.types import (
    BOOL,
    FALSE,
    INFERRED,
    NONE,
    AsyncIterT,
    DictT,
    IterT,
    Kind,
    Mode,
    OptT,
    TupleT,
    Type,
    copy_call,
    holds_views,
    members_of,
    present,
    show,
)
from typethon.syntax.astutil import placed, source_text
from typethon.syntax.expressions import bool_literal, is_none, leaves
from typethon.syntax.flow import may_fall_off
from typethon.syntax.walk import own_nodes
from typethon.typeck.annotations import converted_fix, merged_literals, union_type
from typethon.typeck.choices import Again
from typethon.typeck.conditions import each_branch
from typethon.typeck.instance_tests import read_as
from typethon.typeck.lineage import can_lend
from typethon.typeck.never_returns import refuse_return, result_without_value, returning
from typethon.typeck.places import called_function, gathers_lent, holds_none, is_variable_place, lends
from typethon.typeck.state import FnCtxt
from typethon.typeck.variables import is_lambda_func, named_variable

VIEWED = (ast.ListComp, ast.DictComp, ast.List, ast.Subscript, ast.Call)
CALLED = (ast.Call, ast.Await)
ALWAYS_NONE = "one value of the tuple `{}` returns is always None, so its type must say what else it holds"
WRITE_RESULT = help_only("write the type it returns after the parameters, with `T | None` for that value")
RETURN_COPIES = "return copies of the items"
LEND_OR_COPY = "return a stored value everywhere, or leave out `borrow[...]` and copy the stored one"


def lendable(cx: FnCtxt, value: ast.expr) -> ast.expr:
    if isinstance(value, VIEWED):
        cx.viewable.add(value)
    return value


def view_parts(cx: FnCtxt, value: ast.expr, ret: Type) -> list[ast.expr]:
    if isinstance(value, ast.IfExp):
        return [*view_parts(cx, value.body, ret), *view_parts(cx, value.orelse, ret)]
    if type(ret) is TupleT:
        if not isinstance(value, ast.Tuple) or len(value.elts) != len(ret.elems):
            return [value]
        pairs = zip(value.elts, ret.elems, strict=True)
        return [p for part, t in pairs if holds_views(t) for p in view_parts(cx, part, t)]
    return [value] if holds_views(ret) else []


def lent_value(cx: FnCtxt, value: ast.expr) -> bool:
    return value in cx.lent_items or gathers_lent(cx, value)


def is_view(cx: FnCtxt, value: ast.expr) -> bool:
    var = named_variable(cx, value)
    return var is not None and var.kind is Kind.VIEW


def lent_form(cx: FnCtxt, part: ast.expr) -> bool:
    return is_view(cx, part) if isinstance(part, ast.Name) else lent_value(cx, part)


def view_return(cx: FnCtxt, func: Func, value: ast.expr, ret: Type) -> Type:
    parts = view_parts(cx, value, ret)
    for part in parts:
        lendable(cx, part)
    t = cx.enter.expr(cx, value, ret, Mode.OWN)
    lent = [part for part in parts if lent_form(cx, part)]
    if lent:
        texts = [(part, copy_call(cx.types[part], source_text(part))) for part in lent]
        fix = Fix(RETURN_COPIES, Applicability.UNSAFE, tuple(replaced(p, t) for p, t in texts), (("copy", ""),))
        made = "dict" if isinstance(cx.types[lent[0]], DictT) else "list"
        message = f"`{shown_name(func.name)}` returns a new {made} whose items it only borrows"
        raise error_at(lent[0], Code.MOVE_OUT_OF_BORROW, message, fix)
    return t


def returns_nothing(func: Func, s: ast.Return) -> CompileError:
    who = "this lambda" if func.lam else f"`{shown_name(func.name)}`"
    return error_at(s, Code.INVALID_RETURN_TYPE, f"{who} returns None and cannot return a value")


def check_yield(cx: FnCtxt, y: ast.Yield) -> None:
    func = cx.current()
    assert isinstance(func.ret, IterT)
    cx.types[y] = NONE
    if y.value is None:
        raise error_at(
            y,
            Code.INVALID_GENERATOR,
            f"`{func.name}` yields {show(func.ret.item)}, and a bare `yield` gives None",
        )
    if func.ret.item == INFERRED:
        first_yield(cx, func, y.value)
        return
    t = cx.enter.expr(cx, y.value, func.ret.item, Mode.OWN)
    if t != func.ret.item:
        raise error_at(y.value, Code.INVALID_RETURN_TYPE, f"`{func.name}` yields {show(func.ret.item)}, got {show(t)}")


def first_yield(cx: FnCtxt, func: Func, value: ast.expr) -> None:
    assert isinstance(func.ret, IterT)
    t = cx.enter.expr(cx, value, None, Mode.OWN)
    if t == NONE:
        kind = "AsyncIterator" if isinstance(func.ret, AsyncIterT) else "Iterator"
        raise error_at(value, Code.INVALID_GENERATOR, f"`{func.name}` yields values; an `{kind}[None]` yields nothing")
    func.ret = type(func.ret)(func.ret.func, t)


def infer_return(cx: FnCtxt, func: Func, s: ast.Return) -> None:
    if s.value is None or without_value(cx, s.value):
        cx.bare_returns.setdefault(func.name, s)
        return
    if part_is_none(s.value) or func.name in cx.open_results:
        open_result(cx, func, s.value)
        return
    t = first_return(cx, func, s.value)
    if t == NONE:
        cx.bare_returns.setdefault(func.name, s)
        return
    if cx.bare_returns.pop(func.name, None) is not None:
        widen_return(cx, func, t)
    func.ret = returning(func, t)


def part_is_none(value: ast.expr) -> bool:
    return isinstance(value, ast.Tuple) and any(map(is_none, value.elts))


def result_parts(cx: FnCtxt, func: Func, value: ast.expr) -> tuple[Type, ...]:
    if isinstance(value, ast.Tuple):
        return tuple(NONE if is_none(e) else owned_return(cx, func, e, None) for e in value.elts)
    t = owned_return(cx, func, value, None)
    return t.elems if type(t) is TupleT else (t,)


def joined_part(a: Type, b: Type) -> Type | None:
    if NONE in (a, b) and a != b:
        held = a if b == NONE else b
        return held if isinstance(held, OptT) else OptT(held)
    inner = [t.inner if isinstance(t, OptT) else t for t in (a, b)]
    return None if inner[0] != inner[1] else a if isinstance(a, OptT) else b


def open_result(cx: FnCtxt, func: Func, value: ast.expr) -> None:
    parts = result_parts(cx, func, value)
    have = cx.open_results.get(func.name, parts)
    joined = [joined_part(a, b) for a, b in zip(have, parts, strict=False)]
    if len(have) != len(parts) or None in joined:
        shown = " and ".join(show(TupleT(t)) for t in (have, parts))
        message = f"`{shown_name(func.name)}` returns {shown}"
        raise error_at(value, Code.INVALID_RETURN_TYPE, message, help_only("write the type it returns"))
    cx.open_results[func.name] = tuple(t for t in joined if t is not None)


def widened_parts(cx: FnCtxt, func: Func, value: ast.expr, ret: Type) -> Type:
    have = ret.inner if isinstance(ret, OptT) else ret
    if not isinstance(value, ast.Tuple) or type(have) is not TupleT or len(have.elems) != len(value.elts):
        return ret
    given = zip(have.elems, value.elts, strict=True)
    whole = TupleT(tuple(joined_part(t, NONE) or t if is_none(e) else t for t, e in given))
    return OptT(whole) if isinstance(ret, OptT) else whole


def settle_open(cx: FnCtxt, func: Func) -> None:
    parts = cx.open_results.pop(func.name, None)
    if parts is None:
        return
    if NONE in parts:
        raise error_at(func.node, Code.MISSING_ANNOTATION, ALWAYS_NONE.format(shown_name(func.name)), WRITE_RESULT)
    whole = TupleT(parts)
    returns_as(cx, func, OptT(whole) if cx.bare_returns.pop(func.name, None) is not None else whole)


def widen_return(cx: FnCtxt, func: Func, t: Type) -> None:
    if func.node.returns is None and t != NONE and not isinstance(t, OptT):
        returns_as(cx, func, OptT(t))


def returns_as(cx: FnCtxt, func: Func, t: Type) -> None:
    cx.choices.result = t
    raise Again()


def join_return(cx: FnCtxt, func: Func, got: Type, value: ast.expr) -> None:
    if func.node.returns is not None or got == NONE or func.lends or func.generator:
        return
    have = func.returned
    none = isinstance(have, OptT) or isinstance(got, OptT)
    parts = [part for t in (have, got) if t is not None for part in members_of(t.inner if isinstance(t, OptT) else t)]
    if only_false(func):
        parts = [FALSE if part == BOOL else part for part in parts]
    returns_as(cx, func, union_type(cx, value, merged_literals(list(dict.fromkeys(parts))), none))


def only_false(func: Func) -> bool:
    returns = [n.value for n in own_nodes(func.node) if isinstance(n, ast.Return)]
    flags = [flag for v in returns if v is not None and (flag := bool_literal(v)) is not None]
    return bool(flags) and not any(flags)


def end_open(cx: FnCtxt, func: Func) -> None:
    returned = func.returned
    if func.node.returns is not None or func.generator or is_lambda_func(cx, func) or returned in (NONE, INFERRED):
        return
    if isinstance(returned, OptT) or not may_fall_off(func.node.body, cx.never):
        return
    returns_as(cx, func, OptT(returned))


def close_end(cx: FnCtxt, func: Func) -> None:
    if func.node.returns is not None or not isinstance(func.returned, OptT) or func.generator:
        return
    if not is_lambda_func(cx, func) and may_fall_off(func.node.body):
        end = func.node.body[-1] if func.node.body else func.node
        func.node.body.append(placed(ast.Return(placed(ast.Constant(None), end)), end))


def first_return(cx: FnCtxt, func: Func, value: ast.expr) -> Type:
    if not func.lends:
        return owned_return(cx, func, value, None)
    lent = not isinstance(value, ast.IfExp) and (is_variable_place(cx, value) or lends(cx, value))
    if not lent:
        refuse_lending(cx, func, value)
    return cx.enter.expr(cx, value, None, Mode.READ)


def refuse_lending(cx: FnCtxt, func: Func, value: ast.expr) -> None:
    if func.borrows:
        message = f"`{shown_name(func.name)}` lends its result as `borrow[...]`, and this is a new value"
        raise error_at(value, Code.INVALID_RETURN_TYPE, message, help_only(LEND_OR_COPY))
    lender = called_function(cx, value)
    cx.module.modes.rely(func.name, None if lender is None else lender.name)
    raise CompileError()


def close_return(cx: FnCtxt, func: Func) -> None:
    if func.returned != INFERRED or is_lambda_func(cx, func):
        return
    for value in [s.value for s in own_nodes(func.node) if isinstance(s, ast.Return) and s.value is not None]:
        cx.types[value] = NONE
    func.ret = result_without_value(cx, func)


def stmt_Return(cx: FnCtxt, s: ast.Return) -> None:
    func = cx.current()
    refuse_return(func, s)
    if func.returned == INFERRED and not is_lambda_func(cx, func):
        infer_return(cx, func, s)
    elif func.ret == INFERRED and s.value is not None:
        func.ret = cx.enter.expr(cx, s.value, None, Mode.OWN)
    elif s.value is None:
        if func.returned != NONE:
            message = f"`{func.name}` must return {show(func.returned)}"
            fix = Fix("write `return None`", Applicability.SAFE, (replaced(s, "return None"),))
            raise error_at(s, Code.INVALID_RETURN_TYPE, message, fix if isinstance(func.returned, OptT) else None)
    else:
        returned_value(cx, func, s, s.value)


def returned_value(cx: FnCtxt, func: Func, s: ast.Return, value: ast.expr) -> None:
    ret = func.returned
    if func.generator:
        raise error_at(
            value,
            Code.INVALID_GENERATOR,
            f"generator `{func.name}` cannot return a value; a `for` loop never sees it",
            Fix("end it with a bare `return`", Applicability.SAFE, (replaced(s, "return"),)),
        )
    if ret == NONE:
        if not gives_none(cx, value):
            raise returns_nothing(func, s)
        return
    if holds_none(cx, value, {}):
        widen_return(cx, func, ret)
    if func.lends:
        lent_return(cx, func, value)
        return
    if part_is_none(value) and func.node.returns is None and (wider := widened_parts(cx, func, value, ret)) != ret:
        returns_as(cx, func, wider)
    t = owned_return(cx, func, value, ret)
    if t != ret:
        join_return(cx, func, t, value)
        message = f"`{func.name}` must return {show(ret)}, got {show(t)}"
        raise error_at(s, Code.INVALID_RETURN_TYPE, message, converted_fix(value, t, ret))


def gives_none(cx: FnCtxt, value: ast.expr) -> bool:
    if isinstance(value, ast.IfExp):
        given = all(each_branch(cx, value, lambda branch: gives_none(cx, branch)))
    elif not holds_none(cx, value, {}):
        return cx.enter.expr(cx, value, None, Mode.READ) == NONE
    else:
        given = True
    cx.types[value] = NONE
    return given


def without_value(cx: FnCtxt, value: ast.expr) -> bool:
    called = isinstance(value, ast.IfExp) and all(isinstance(v, CALLED) or is_none(v) for v in leaves(value))
    return gives_none(cx, value) if called else holds_none(cx, value, {})


def owned_return(cx: FnCtxt, func: Func, value: ast.expr, ret: Type | None) -> Type:
    if gives_lent(cx, value) and can_lend(cx, func.name, func.node) and cx.module.modes.request(func):
        raise CompileError()
    if ret is not None and holds_views(ret):
        return view_return(cx, func, value, ret)
    return cx.enter.expr(cx, value, ret, Mode.OWN)


def gives_lent(cx: FnCtxt, value: ast.expr) -> bool:
    if isinstance(value, ast.IfExp):
        return gives_lent(cx, value.body) or gives_lent(cx, value.orelse)
    return lends(cx, value)


def lent_return(cx: FnCtxt, func: Func, value: ast.expr) -> None:
    ret = func.returned
    if isinstance(value, ast.IfExp):
        each_branch(cx, value, lambda branch: lent_return(cx, func, branch))
        cx.types[value] = ret
        return
    if is_none(value) and isinstance(ret, OptT):
        read_as(cx, value, ret)
        return
    lent = is_variable_place(cx, value) or lends(cx, value)
    t = cx.enter.expr(cx, value, ret if holds_none(cx, value, {}) else None, Mode.READ)
    if not lent or t not in (ret, present(ret)):
        refuse_lending(cx, func, value)
