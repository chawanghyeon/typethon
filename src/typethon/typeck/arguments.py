import ast
from collections.abc import Callable, Iterable, Sequence
from functools import partial

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    Applicability,
    CompileError,
    Fix,
    error_at,
    help_only,
    replaced,
    span_of,
    top_of,
)
from typethon.lowering.keywords import (
    Hidden,
    Spread,
    callee_names,
    keyword_binding,
    loose_params,
    matched_call,
    parameters_of,
    spread_arguments,
    spread_over,
    takes_keywords,
    unnamed_spread,
)
from typethon.middle.natives import Native
from typethon.middle.program import Extern, FnDef, Func, FunctionValue, Keyed, Param, ParamKind, Rewrite
from typethon.middle.types import (
    BYTES,
    JSONV,
    STR,
    ClassT,
    DictT,
    EnumT,
    FrozenSetT,
    ListT,
    Mode,
    OptT,
    SetT,
    TupleT,
    Type,
    UnionT,
    VarTupleT,
    components,
    members_of,
    present,
    show,
)
from typethon.syntax.arguments import Parameters, fixed_parameters
from typethon.syntax.astutil import operand_text, placed, put_for, side_by_side, source_text, stands_for, write_as
from typethon.syntax.calls import calls_builtin, named_argument, starred
from typethon.syntax.expressions import impure, is_place
from typethon.syntax.new_nodes import called, loaded, part_of
from typethon.syntax.walk import copied, walk
from typethon.typeck.annotations import converted_fix
from typethon.typeck.bare_types import bare_result
from typethon.typeck.narrowing import forget, held_members, narrow_again
from typethon.typeck.none_asserts import held_help
from typethon.typeck.packed_keywords import unmade, unmade_keyword
from typethon.typeck.state import FnCtxt
from typethon.typeck.tables import as_builtin, declared_as
from typethon.typeck.typed_dict_calls import typed_hint
from typethon.typeck.typed_reads import typed_first
from typethon.typeck.variables import held_read, named_variable, require_settled
from typethon.typeck.whole_arguments import whole_argument

OTHER_FORMS: dict[type, tuple[str, type | None]] = {
    ListT: ("tuple", VarTupleT),
    VarTupleT: ("list", ListT),
    SetT: ("frozenset", FrozenSetT),
}


def extern(cx: FnCtxt, e: ast.Call, found: Native) -> Type:
    cx.calls[e] = Extern(found.c)
    return found.result


def rewritten_call(cx: FnCtxt, e: ast.expr, call: ast.expr) -> Type:
    write_as(call, e)
    t = cx.enter.expr(cx, call, None, Mode.OWN)
    cx.rewrites[e] = Rewrite(call)
    return t


def read_all(cx: FnCtxt, e: ast.Call, params: Iterable[Type], what: str) -> None:
    typed_arguments(cx, e, [(p, Mode.READ) for p in params], what)


def called_instead(cx: FnCtxt, e: ast.Call, callee: Func, args: list[ast.expr], what: str) -> Type:
    e.func, e.args = loaded(callee.name, e.func), args
    return cx.enter.invoke(cx, e, callee, callee.params, what)


def no_keywords(e: ast.Call) -> None:
    if e.keywords:
        raise error_at(e, Code.UNSUPPORTED_SYNTAX, "keyword arguments are not supported")


def read_args(cx: FnCtxt, e: ast.Call, name: str, signature: tuple[Sequence[Type | None], Type]) -> Type:
    params, ret = signature
    typed_arguments(cx, e, [(p, Mode.READ) for p in params], f"`{name}`")
    return ret


def declare_fix(annotation: ast.expr, got: Type) -> Fix:
    return Fix(f"declare it `{show(got)}`", Applicability.UNSAFE, (replaced(annotation, show(got)),))


DISPLAYED = (ast.List, ast.Set, ast.ListComp, ast.SetComp)


def packed_tuple(e: ast.Call, extra: list[ast.expr]) -> ast.expr:
    if len(extra) == 1 and isinstance(extra[0], ast.Starred):
        items = extra[0].value
        if isinstance(items, ast.GeneratorExp):
            items = placed(ast.ListComp(items.elt, items.generators), items)
        made = isinstance(items, DISPLAYED) or calls_builtin(items, "sorted") or calls_builtin(items, "list")
        return called("tuple", [items], extra[0]) if made else items
    if any(isinstance(a, ast.Starred) for a in extra):
        return called("tuple", [placed(ast.List(list(extra), ast.Load()), extra[0])], extra[0])
    packed = ast.Tuple(list(extra), ast.Load())
    if not extra:
        return placed(packed, e)
    placed(packed, extra[0])
    packed.end_lineno, packed.end_col_offset = extra[-1].end_lineno, extra[-1].end_col_offset
    return packed


Wanted = tuple[Type | None, Mode]


def each_read_first(
    cx: FnCtxt, given: list[ast.expr], expected: list[Wanted], typed: Callable[[int, Wanted], Type]
) -> list[Type]:
    found, ended = list[Type](), dict[str, Type]()
    for i, wanted in enumerate(expected):
        known = dict(cx.narrowed)
        found.append(typed(i, wanted))
        if wanted[1] is Mode.INOUT and is_place(given[i]) and not impure(given[i]):
            ended |= narrow_again(cx, known)
    forget(cx, ended)
    return found


def typed_arguments(cx: FnCtxt, e: ast.Call, expected: list[tuple[Type | None, Mode]], what: str) -> list[Type]:
    given = cx.arguments.get(e, e.args)
    arity(e, given, len(expected), what)
    return each_read_first(cx, given, expected, lambda i, wanted: typed_nth(cx, given, i, wanted, what))


def typed_nth(cx: FnCtxt, given: list[ast.expr], i: int, wanted: tuple[Type | None, Mode], what: str) -> Type:
    got = read_argument(cx, given, i, wanted)
    return require_type(cx, given[i], got, wanted[0], (i, what))


def read_argument(cx: FnCtxt, given: list[ast.expr], i: int, wanted: tuple[Type | None, Mode]) -> Type:
    t, mode = wanted
    got = cx.enter.expr(cx, given[i], t, mode)
    held = got.rules.reads_as if isinstance(got, ClassT) and BYTES in (t, present(t)) else ""
    if not held or mode is Mode.INOUT:
        return got
    given[i] = put_for(part_of(given[i], held, given[i]), given[i])
    return cx.enter.expr(cx, given[i], t, mode)


def strict_arguments(cx: FnCtxt, e: ast.Call, expected: list[tuple[Type | None, Mode]], what: str) -> list[Type]:
    given = cx.arguments.get(e, e.args)
    arity(e, given, len(expected), what)
    return each_read_first(cx, given, expected, lambda i, wanted: typed_argument(cx, given[i], wanted, i, what))


def typed_argument(cx: FnCtxt, a: ast.expr, wanted: tuple[Type | None, Mode], i: int, what: str) -> Type:
    t, mode = wanted
    return require_type(cx, a, cx.enter.expr(cx, a, t, mode), t, (i, what))


def require_type(cx: FnCtxt, a: ast.expr, got: Type, t: Type | None, place: tuple[int, str]) -> Type:
    i, what = place
    if t is not None and got != t:
        reject_packed(cx, a, t, place)
        wanted = cx.libraries.asked(t)
        raise undelivered(cx, a, place, wanted, got) or error_at(
            a,
            Code.INVALID_ARGUMENT_TYPE,
            f"{named_argument(cx.errors.text_at(a), a, i)} of {what} must be {show(wanted)}, got {show(got)}",
            whole_argument(cx, a, value_fix(cx, a, got, wanted), wanted, place) or decoded(a, got, wanted),
        )
    return got


def decoded(a: ast.expr, got: Type, wanted: Type) -> Fix | None:
    return help_only(f"pass its text: `{operand_text(a)}.decode()`") if (got, wanted) == (BYTES, STR) else None


def reject_packed(cx: FnCtxt, a: ast.expr, t: Type, place: tuple[int, str]) -> None:
    if not isinstance(t, VarTupleT) or not isinstance(a, ast.Tuple) or starred(a.elts):
        return
    for k, part in enumerate(a.elts):
        require_type(cx, part, cx.types.get(part, t.elem), t.elem, (place[0] + k, place[1]))


def undelivered(cx: FnCtxt, a: ast.expr, place: tuple[int, str], wanted: Type, got: Type) -> CompileError | None:
    name = place[1].strip("`")
    callee = cx.funcs.get(name) or cx.funcs.get(f"{name}.__init__")
    caller = cx.libraries.caller_of(name, a.id if isinstance(a, ast.Name) else "")
    if callee is None or caller is None:
        return None
    param = callee.params[place[0]].name
    arg = next(n for n in fixed_parameters(callee.node.args) if n.arg == param)
    fix = None if arg.annotation is None else declare_fix(arg.annotation, got)
    message = f"`{param}` is declared {show(wanted)}, but {caller} gives it {show(got)}"
    return error_at(arg.annotation or arg, Code.INVALID_ARGUMENT_TYPE, message, fix)


def value_fix(cx: FnCtxt, a: ast.expr, seen: Type, wanted: Type) -> Fix | None:
    got = UnionT(tuple(held_members(cx, a, seen))) if isinstance(seen, UnionT) else seen
    if not isinstance(got, EnumT) or cx.enums[got.name].value_type() != wanted:
        converted = None if cx.uses.get(a) is Mode.INOUT else converted_fix(a, got, wanted)
        fix = bare_result(cx, a, wanted) or converted or typed_hint(cx, got, wanted)
        held = held_help(cx, a, got) if isinstance(got, OptT) and got.inner == wanted else None
        other = as_builtin(cx, a, got, wanted) or as_sequence(a, got, wanted)
        return fix or held or declared_as(cx, a, got, wanted) or other
    text = f"{operand_text(a)}.value"
    return Fix(f"pass its value: `{text}`", Applicability.UNSAFE, (replaced(a, text),))


def as_list_display(a: ast.expr, got: Type, wanted: Type) -> Fix | None:
    held = next((m for m in members_of(present(wanted) or wanted) if isinstance(m, ListT)), None)
    if held is None or isinstance(held, VarTupleT) or not isinstance(got, TupleT) or set(got.elems) != {held.elem}:
        return None
    display = stands_for(a)
    text = f"[{', '.join(map(source_text, display.elts))}]" if isinstance(display, ast.Tuple) else ""
    made = text or f"list({source_text(a)})"
    return Fix(f"pass a list: `{made}`", Applicability.UNSAFE, (replaced(a, made),))


def as_sequence(a: ast.expr, got: Type, wanted: Type) -> Fix | None:
    if isinstance(got, TupleT):
        return as_list_display(a, got, wanted)
    name, other = OTHER_FORMS.get(type(got), ("", None))
    held = [m for m in members_of(present(wanted) or wanted) if type(m) is other]
    if not any(components(m) == components(got) for m in held):
        return None
    text = f"{name}({source_text(a)})"
    return Fix(f"pass a `{name}` of its items: `{text}`", Applicability.UNSAFE, (replaced(a, text),))


def arity(e: ast.Call, given: list[ast.expr], count: int | tuple[int, ...], what: str) -> None:
    counts = (count,) if isinstance(count, int) else count
    if len(given) not in counts:
        takes = " or ".join(map(str, counts))
        raise error_at(e, Code.INVALID_ARGUMENTS, f"{what} takes {takes} argument(s), got {len(given)}")


def bind_arguments(cx: FnCtxt, e: ast.Call, params: list[tuple[str, ast.expr | None]], what: str) -> None:
    names = [name for name, _ in params]
    if len(e.args) > len(names):
        return
    required = [name for name, default in params if default is None]
    bind_given(cx, e, params, matched_call(e, Parameters(names, required=required), what).given)


def bind_given(cx: FnCtxt, e: ast.Call, params: list[tuple[str, ast.expr | None]], given: dict[str, ast.expr]) -> None:
    cx.arguments[e] = [
        given[name] if default is None else given.get(name) or default_value(cx, default, e) for name, default in params
    ]


def default_value(cx: FnCtxt, default: ast.expr, at: ast.Call) -> ast.expr:
    made = placed(copied(default), at)
    cx.defaulted |= {n for n in walk(made) if isinstance(n, ast.Name)}
    return made


def bound_keywords(e: ast.Call, names: list[str], what: str, positional: int | None = None) -> dict[str, ast.expr]:
    return matched_call(e, Parameters(names, positional, takes_extra=True), what).given


def bind_packed(cx: FnCtxt, e: ast.Call, params: list[Param], what: str, names: tuple[str, str]) -> None:
    if takes_keywords(params):
        found = keyword_binding(e, params, what, names, Hidden(cx.fresh, cx.taken))
    else:
        found = matched_call(e, parameters_of(params), what)
    packed = next((p.name for p in params if p.kind is ParamKind.PACKED), None)
    if packed is not None:
        found.given[packed] = packed_tuple(e, found.extra)
    bind_given(cx, e, [(p.name, p.default) for p in params], found.given)


KNOWN_PARTS = (ast.Attribute, ast.Subscript, ast.Call, ast.Await, ast.Tuple)


def starred_type(cx: FnCtxt, e: ast.expr) -> Type | None:
    if not isinstance(e, KNOWN_PARTS) or calls_builtin(e, "tuple"):
        var = named_variable(cx, e)
        return None if var is None else var.type
    t = cx.enter.expr(cx, cx.bindings.copied(e) if impure(e) else e, None, Mode.READ)
    return t if type(t) is TupleT else None


def starred_reads(cx: FnCtxt, e: ast.expr, times: int) -> list[ast.expr]:
    return held_read(cx, e, times) if impure(e) else [e, *(cx.bindings.copied(e) for _ in range(times - 1))]


def passed_mode(cx: FnCtxt, a: ast.expr, p: Param) -> Mode:
    if p.mode is Mode.INOUT:
        cx.temporaries.add(a)
    return p.mode


def fill_from_keys(cx: FnCtxt, e: ast.Call, params: list[Param], what: str, names: tuple[str, str]) -> None:
    given, loose = [kw.value for kw in e.keywords if kw.arg is None], loose_params(e, params)
    if len(given) != 1 or not loose:
        return
    value = given[0]
    t = cx.enter.expr(cx, value, None, Mode.READ)
    if not is_place(value):
        raise unnamed_spread(value)
    if t == JSONV:
        message = f"an `Any` that fills the parameters of {what} is checked first"
        raise error_at(value, Code.INVALID_ARGUMENT_TYPE, message, typed_first(cx, value, DictT(STR, JSONV)))
    if not isinstance(t, DictT) or t.key != STR:
        raise error_at(value, Code.INVALID_ARGUMENT_TYPE, f"`**` in a call takes a `dict` of `str` keys, got {show(t)}")
    for p in loose:
        if unmade(cx, t, p):
            raise unmade_keyword(cx, value, p, params, what)
        if t.value != JSONV and not takes(p.type, t.value):
            raise unfit_keys(cx, value, p, t.value, what)
    spread = Spread(value, partial(read_again, cx, value), partial(default_value, cx, at=e), names)
    spread_over(e, params, loose, spread, Hidden(cx.fresh, cx.taken))


def takes(wanted: Type, given: Type) -> bool:
    return wanted == given or given in members_of(present(wanted) or wanted) or wanted == JSONV


def unfit_keys(cx: FnCtxt, value: ast.expr, p: Param, given: Type, what: str) -> CompileError:
    message = f"`{source_text(value)}` may give `{p.name}` of {what} {show(given)}, and it takes {show(p.type)}"
    advice = help_only("declare it `dict[str, Any]`, so each value is checked for its parameter")
    return error_at(value, Code.INVALID_ARGUMENT_TYPE, message, advice)


def names_in(cx: FnCtxt, name: str, node: ast.AST) -> tuple[str, str]:
    return callee_names(name, top_of(cx.errors.tops, span_of(node).file).module)


def names_of(cx: FnCtxt, callee: Func) -> tuple[str, str]:
    name = callee.node.name
    return names_in(cx, f"{callee.owner}.{name}" if callee.owner else name, callee.node)


def bind_call(cx: FnCtxt, e: ast.Call, params: list[Param], what: str, names: tuple[str, str]) -> list[ast.expr]:
    spread_arguments(e, partial(starred_type, cx), partial(starred_reads, cx))
    only = set() if takes_keywords(params) else {p.name for p in params if p.only}
    by_name = next((kw for kw in e.keywords if kw.arg in only), None)
    if by_name is not None:
        raise error_at(by_name.value, Code.INVALID_ARGUMENTS, f"{what} takes `{by_name.arg}` by position only")
    fill_from_keys(cx, e, params, what, names)
    if any(p.kind is not ParamKind.POSITIONAL for p in params):
        bind_packed(cx, e, params, what, names)
    else:
        bind_arguments(cx, e, [(p.name, p.default) for p in params], what)
    return cx.arguments.get(e, e.args)


def called_result(cx: FnCtxt, e: ast.Call, callee: Func) -> Type:
    require_settled(cx, callee, e)
    cx.calls[e] = FnDef(callee.name)
    if callee.lends and not callee.coroutine:
        cx.lookups.add(e)
    return callee.ret


def read_again(cx: FnCtxt, place: ast.expr) -> ast.expr:
    read = copied(place, {id(n) for n in walk(place) if isinstance(n, FunctionValue)})
    if is_place(read):
        read.ctx = ast.Load()
    twins = dict(side_by_side(place, read))
    for old, new in twins.items():
        if isinstance(old, ast.Name) and isinstance(new, ast.Name) and old in cx.bindings.keys:
            cx.bindings.keys[new] = cx.bindings.keys[old]
        elif isinstance(old, ast.Call) and isinstance(new, ast.Call) and old in cx.keyed:
            cx.keyed[new] = keyed_again(cx, cx.keyed[old], twins)
        elif isinstance(old, ast.Subscript) and isinstance(new, ast.Subscript) and old in cx.entered:
            cx.entered.add(new)
    return read


def keyed_again(cx: FnCtxt, keyed: Keyed, twins: dict[ast.AST, ast.AST]) -> Keyed:
    keys = twins[keyed.keys]
    assert isinstance(keys, ast.ListComp)
    if keyed.hidden is None:
        return Keyed(keys, None)
    name, source = keyed.hidden
    twin = twins.get(source)
    return Keyed(keys, (name, twin if isinstance(twin, ast.expr) else read_again(cx, source)))
