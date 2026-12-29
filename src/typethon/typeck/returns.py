import ast
from dataclasses import replace

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, CompileError, Fix, error_at, help_only, replaced
from typethon.middle.function_names import shown_name
from typethon.middle.program import Func, Rewrite
from typethon.middle.types import (
    BOOL,
    FALSE,
    INFERRED,
    JSONV,
    NONE,
    AsyncIterT,
    CoroT,
    DictT,
    IterT,
    Kind,
    ListT,
    Mode,
    OptT,
    TupleT,
    Type,
    copy_call,
    diverges,
    holds_views,
    immutable,
    members_of,
    or_none,
    present,
    shared_items,
    show,
)
from typethon.syntax.astutil import placed, source_text, stands_for
from typethon.syntax.calls import empty_table, steps_of
from typethon.syntax.expressions import access_path, bool_literal, is_none, leaves, named, takes_slice
from typethon.syntax.flow import may_fall_off
from typethon.syntax.walk import own_nodes
from typethon.typeck.annotations import converted_fix, merged_literals, union_type
from typethon.typeck.choices import Again
from typethon.typeck.conditions import each_branch, each_leaf
from typethon.typeck.copying import copied_value
from typethon.typeck.instance_tests import read_as
from typethon.typeck.joins import any_beside
from typethon.typeck.library_objects import held_by_library
from typethon.typeck.mixed_displays import as_any
from typethon.typeck.never_returns import refuse_return, result_of_overrides, result_without_value, returning
from typethon.typeck.open_steps import tell_choices
from typethon.typeck.places import gathers_lent, holds_none, is_variable_place, lends, variable_place
from typethon.typeck.state import FnCtxt
from typethon.typeck.tables import as_builtin, declared_as
from typethon.typeck.variables import is_lambda_func, named_variable
from typethon.validate.function_rules import values_returned

VIEWED = (ast.ListComp, ast.DictComp, ast.List, ast.BinOp, ast.Subscript, ast.Call)
CALLED = (ast.Call, ast.Await)
ALWAYS_NONE = "one value of the tuple `{}` returns is always None, so its type must say what else it holds"
WRITE_RESULT = help_only("write the type it returns after the parameters, with `T | None` for that value")
UNSEEN = ("bool", "len", "list", "str", "sum", "tuple")
RETURN_COPIES = "return copies of the items"
NEW_ITEMS = "make new items for the result, as a copy of one runs its `__del__` once more or raises"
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


def ends_here(cx: FnCtxt, func: Func, part: ast.expr) -> bool:
    var = named_variable(cx, access_path(part)[0]) if takes_slice(part) else None
    after = any(isinstance(n, ast.Try) and n.finalbody for n in own_nodes(func.node))
    return var is not None and var.kind is Kind.LOCAL and not after


def view_return(cx: FnCtxt, func: Func, value: ast.expr, ret: Type) -> Type:
    parts = view_parts(cx, value, ret)
    for part in parts:
        lendable(cx, part)
    t = cx.enter.expr(cx, value, ret, Mode.OWN)
    lent = [part for part in parts if lent_form(cx, part)]
    if lent:
        texts = [(part, copy_call(cx.types[part], source_text(part))) for part in lent]
        fix = Fix(RETURN_COPIES, Applicability.UNSAFE, tuple(replaced(p, t) for p, t in texts), (("copy", ""),))
        stays = [part for part in lent if not ends_here(cx, func, part)]
        fix = replace(fix, copies=tuple(item for part in stays for item in shared_items(cx.types[part])))
        made = "dict" if isinstance(cx.types[lent[0]], DictT) else "list"
        kept = all(copied_value(cx, part, cx.types[part]) for part in lent)
        message = f"`{shown_name(func.name)}` returns a new {made} whose items it only borrows"
        raise error_at(lent[0], Code.MOVE_OUT_OF_BORROW, message, fix if kept else help_only(NEW_ITEMS))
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
    if holds_none(cx, y.value, {}):
        widen_yield(cx, func)
    t = cx.enter.expr(cx, y.value, func.ret.item, Mode.OWN)
    if t != func.ret.item:
        if present(t) == func.ret.item:
            widen_yield(cx, func)
        raise error_at(y.value, Code.INVALID_RETURN_TYPE, f"`{func.name}` yields {show(func.ret.item)}, got {show(t)}")


def widen_yield(cx: FnCtxt, func: Func) -> None:
    if func.node.returns is None and isinstance(func.ret, IterT) and not isinstance(func.ret.item, OptT):
        returns_as(cx, func, replace(func.ret, item=OptT(func.ret.item)))


def first_yield(cx: FnCtxt, func: Func, value: ast.expr) -> None:
    assert isinstance(func.ret, IterT)
    given = [n.value for n in own_nodes(func.node) if isinstance(n, ast.Yield) and n.value is not None]
    if is_none(value) and not all(map(is_none, given)):
        return
    t = cx.enter.expr(cx, value, None, Mode.OWN)
    if t == NONE:
        kind = "AsyncIterator" if isinstance(func.ret, AsyncIterT) else "Iterator"
        raise error_at(value, Code.INVALID_GENERATOR, f"`{func.name}` yields values; an `{kind}[None]` yields nothing")
    if any(map(is_none, given)):
        returns_as(cx, func, replace(func.ret, item=or_none(t)))
    func.ret = replace(func.ret, item=t)


def infer_lent(cx: FnCtxt, func: Func, value: ast.expr) -> None:
    func.ret = cx.enter.expr(cx, value, None, Mode.READ)
    func.borrows = func.lends = not immutable(func.ret)
    if not func.lends:
        cx.enter.expr(cx, value, func.ret, Mode.OWN)


def infer_return(cx: FnCtxt, func: Func, s: ast.Return) -> None:
    if s.value is None or without_value(cx, s.value):
        cx.bare_returns.setdefault(func.name, s)
        return
    if empty_table(s.value) or (isinstance(s.value, ast.Tuple) and not s.value.elts):
        cx.empty_returns.setdefault(func.name, s.value)
        return
    if part_is_none(s.value) or func.name in cx.open_results:
        open_result(cx, func, s.value)
        return
    t = owned_return(cx, func, s.value, None)
    if diverges(t) and s.value is not func.node.body[-1]:
        return
    if t == NONE:
        cx.bare_returns.setdefault(func.name, s)
        return
    if cx.bare_returns.pop(func.name, None) is not None:
        returns_as(cx, func, t if isinstance(t, OptT) else OptT(t))
    if cx.empty_returns.pop(func.name, None) is not None:
        returns_as(cx, func, t)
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
    if func.node.returns is not None or got == NONE or func.generator:
        return
    have = func.returned
    none = isinstance(have, OptT) or isinstance(got, OptT)
    parts = [part for t in (have, got) if t is not None for part in members_of(t.inner if isinstance(t, OptT) else t)]
    if only_false(func):
        parts = [FALSE if part == BOOL else part for part in parts]
    try:
        whole = union_type(cx, value, merged_literals(list(dict.fromkeys(parts))), none)
    except CompileError as error:
        fix = as_any(cx, value)
        if fix is None:
            raise
        raise CompileError(*(replace(d, fix=fix) for d in error.diagnostics), files=error.files) from None
    returns_as(cx, func, whole)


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


def close_return(cx: FnCtxt, func: Func) -> None:
    if func.returned != INFERRED or is_lambda_func(cx, func):
        return
    empty = cx.empty_returns.pop(func.name, None)
    if empty is not None:
        told = result_of_overrides(cx, func)
        t = told if type(told) in (ListT, DictT) else cx.enter.expr(cx, empty, None, Mode.OWN)
        returns_as(cx, func, t if cx.bare_returns.pop(func.name, None) is None else OptT(t))
    for value in values_returned(func.node):
        cx.types[value] = NONE
    func.ret = result_without_value(cx, func)


def stmt_Return(cx: FnCtxt, s: ast.Return) -> None:
    func = cx.current()
    refuse_return(func, s)
    if func.returned == INFERRED and func.lends and s.value is not None:
        infer_lent(cx, func, s.value)
    elif func.returned == INFERRED and not is_lambda_func(cx, func):
        infer_return(cx, func, s)
    elif func.returned == INFERRED and s.value is not None:
        given = cx.enter.expr(cx, s.value, None, Mode.OWN)
        func.ret = replace(func.ret, result=given) if isinstance(func.ret, CoroT) else given
    elif s.value is None:
        if func.returned != NONE:
            message = f"`{func.name}` must return {show(func.returned)}"
            fix = Fix("write `return None`", Applicability.SAFE, (replaced(s, "return None"),))
            raise error_at(s, Code.INVALID_RETURN_TYPE, message, fix if isinstance(func.returned, OptT) else None)
    else:
        returned_value(cx, func, s, s.value)


def returned_fix(cx: FnCtxt, value: ast.expr, got: Type, ret: Type) -> Fix | None:
    found = converted_fix(value, got, ret) or declared_as(cx, value, got, ret) or as_builtin(cx, value, got, ret)
    if found is not None or got != OptT(ret):
        return found
    return help_only(f"annotate the result `{show(got)}`, or return another value where this one is None")


def handed_over(cx: FnCtxt, value: ast.expr, ret: Type | None) -> ast.expr | None:
    call = stands_for(value)
    loop = value.generators[0] if isinstance(value, ast.DictComp | ast.ListComp) else None
    if loop is None or not isinstance(call, ast.Call) or not named(call.func, ("dict", "list")):
        return None
    source = loop.iter
    var = named_variable(cx, source) if isinstance(source, ast.Name) else None
    if var is None or var.kind not in (Kind.LOCAL, Kind.OWN):
        return None
    held = held_by_library(cx, source)
    whole = variable_place(cx, held)
    made = isinstance(whole, DictT if named(call.func, ("dict",)) else ListT) and ret in (None, whole, OptT(whole))
    return held if made and shared_items(whole) else None


def bare_end(s: ast.Return, value: ast.expr) -> Fix:
    written = stands_for(value)
    steps = [n for n in steps_of(written) if not isinstance(n, ast.Call) or not named(n.func, UNSEEN)]
    if not steps:
        return Fix("end it with a bare `return`", Applicability.SAFE, (replaced(s, "return"),))
    if not isinstance(written, ast.Call):
        return help_only("do what the value does in a statement of its own, and end it with a bare `return`")
    both = f"{source_text(value)}; return"
    return Fix(f"write `{both}`", Applicability.SAFE, (replaced(s, both),))


def returned_value(cx: FnCtxt, func: Func, s: ast.Return, value: ast.expr) -> None:
    ret = func.returned
    if func.generator and ret == NONE:
        raise error_at(
            value,
            Code.INVALID_GENERATOR,
            f"generator `{func.name}` returns a value, and its annotation names none, as `Generator[T, None, R]` does",
            bare_end(s, value),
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
    returned_any(cx, func, value, ret)
    if t == NONE and not diverges(t):
        widen_return(cx, func, ret)
    if t == NONE and isinstance(ret, OptT):
        cx.nothing.add(value)
    elif t != ret and not diverges(t):
        join_return(cx, func, t, value)
        message = f"`{func.name}` must return {show(ret)}, got {show(t)}"
        raise error_at(s, Code.INVALID_RETURN_TYPE, message, returned_fix(cx, value, t, ret))


def returned_any(cx: FnCtxt, func: Func, value: ast.expr, ret: Type) -> None:
    written = func.node.returns is not None or func.generator or is_lambda_func(cx, func)
    if not written and any_beside(cx, value, ret):
        returns_as(cx, func, OptT(JSONV) if isinstance(ret, OptT) else JSONV)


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
    return gives_none(cx, value) if called else all(holds_none(cx, part, {}) for part in leaves(value))


def owned_return(cx: FnCtxt, func: Func, value: ast.expr, ret: Type | None) -> Type:
    tell_choices(cx, value, ret)
    if func.may_borrow:
        cx.given_back.update(*each_leaf(cx, value, lambda part: {part} if lends(cx, part) else set[ast.expr]()))
    whole = handed_over(cx, value, ret)
    if whole is not None:
        cx.rewrites[value] = Rewrite(whole)
        t = cx.types[value] = cx.enter.expr(cx, whole, None, Mode.OWN)
        return t if ret is None else cx.enter.coerce(cx, value, t, ret, Mode.OWN)
    if ret is not None and holds_views(ret):
        return view_return(cx, func, value, ret)
    return cx.enter.expr(cx, value, ret, Mode.OWN)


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
    if not lent or value in cx.json_calls or t not in (ret, present(ret)):
        message = f"`{shown_name(func.name)}` lends its result as `borrow[...]`, and this is a new value"
        raise error_at(value, Code.INVALID_RETURN_TYPE, message, help_only(LEND_OR_COPY))
