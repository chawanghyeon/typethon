import ast
from collections.abc import Callable, Sequence
from contextlib import suppress
from functools import partial

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, CompileError, Fix, error_at, help_only, replaced
from typethon.lowering.iterables import loop_only
from typethon.middle.natives import COPIED
from typethon.middle.program import FOLDED, GATHERED, Collect, Gather, Rewrite, Steps, Taking, accumulator, taken_from
from typethon.middle.shared_copies import copied_items
from typethon.middle.types import (
    BOOL,
    FLOAT,
    INFERRED,
    INT,
    JSONV,
    LOST,
    STR,
    ClassT,
    DictT,
    DynT,
    FrozenSetT,
    Kind,
    ListT,
    Mode,
    OptT,
    Prim,
    SetT,
    TupleT,
    Type,
    VarTupleT,
    dict_type,
    fits,
    item_type,
    present,
    set_type,
    shared_items,
    show,
)
from typethon.syntax.astutil import placed, source_text, stands_for
from typethon.syntax.calls import called_name, calls_builtin, method_call, starred, viewed_result
from typethon.syntax.comprehensions import each_of, gathered_first, stored_pair
from typethon.syntax.expressions import (
    access_path,
    all_leaves,
    dotted_name,
    is_none,
    is_place,
    leaves,
    named,
    same_expression,
    string_literal,
    text_keys,
)
from typethon.syntax.flow import stops_while
from typethon.syntax.names import plain_names, without_names
from typethon.syntax.new_nodes import called, called_method, loaded, store_name
from typethon.syntax.scopes import Comprehension
from typethon.syntax.walk import own_nodes, walk
from typethon.typeck.annotations import converted_fix
from typethon.typeck.any_lending import holds_any, read_as_lent
from typethon.typeck.any_paths import looped_any
from typethon.typeck.arguments import rewritten_call
from typethon.typeck.assignments import lendable_part
from typethon.typeck.blocks import block
from typethon.typeck.conditions import each_branch, each_leaf
from typethon.typeck.filled_fields import empties_fix
from typethon.typeck.float_starts import floats_in_display, floats_in_rows
from typethon.typeck.iteration import iterated
from typethon.typeck.joins import optional_of, sides, value_joined
from typethon.typeck.library_objects import held_by_library, held_by_result
from typethon.typeck.lineage import PENDING, method_named
from typethon.typeck.method_calls import base_type
from typethon.typeck.mixed_displays import as_any
from typethon.typeck.narrowing import is_opened
from typethon.typeck.none_asserts import held_help
from typethon.typeck.open_types import item_value
from typethon.typeck.places import is_variable_place, variable_place
from typethon.typeck.reductions import reduced_item
from typethon.typeck.returns import lent_value
from typethon.typeck.state import FnCtxt
from typethon.typeck.typed_dict_calls import typed_display
from typethon.typeck.typed_reads import require_key
from typethon.typeck.variables import named_variable
from typethon.validate.syntax import collected

COLLECTED: dict[Gather, Type] = {Gather.ANY: BOOL, Gather.ALL: BOOL, Gather.JOIN: STR}
STOPPING = (Gather.ANY, Gather.ALL, Gather.FIRST)
SPREAD_WHOLE: dict[type | None, Gather] = {
    ListT: Gather.POUR,
    **dict.fromkeys((SetT, FrozenSetT, DictT), Gather.UNITE),
}
SPREAD_INTO = {Gather.LIST: (Gather.POUR,), Gather.SET: (Gather.UNITE,)}
KNOWN = Prim | ListT | DictT | SetT | TupleT | VarTupleT | ClassT | DynT
UNKNOWN = (INFERRED, JSONV, LOST, PENDING)


def held_any(t: Type) -> Type:
    return t.value if isinstance(t, DictT) else t


def comprehension_loop(e: Comprehension, name: str, mode: Gather, limit: int | None = None) -> ast.For:
    value = collected(e)
    added = Collect(name, value, mode, value)
    added.limit = limit
    body: list[ast.stmt] = [added]
    for g in reversed(e.generators):
        for c in reversed(g.ifs):
            body = [placed(ast.If(test=c, body=body, orelse=[]), c)]
        loop = placed(ast.For(target=g.target, iter=g.iter, body=body, orelse=[]), e)
        body = [loop]
        if (mode in STOPPING or limit is not None) and g is not e.generators[0]:
            loop.orelse.append(placed(ast.Continue(), e))
            body.append(placed(ast.Break(), e))
    outermost = body[0]
    assert isinstance(outermost, ast.For)
    return outermost


def listed_whole(cx: FnCtxt, e: ast.ListComp) -> ast.expr | None:
    made = cx.taken.get(e.elt.id) if isinstance(e.elt, ast.Name) else None
    if made is None or made.how is not Taking.LISTS or len(e.generators) > 1 or e.generators[0].ifs:
        return None
    given = e.generators[0].iter
    held = variable_place(cx, given) if is_place(given) and not named(given, cx.enums) else None
    return given if isinstance(held, ListT) and holds_any(held) else None


def rows_of_any(cx: FnCtxt, e: ast.ListComp) -> ast.expr | None:
    part = e.generators[0]
    if len(e.generators) != 1 or part.ifs or not same_expression(e.elt, part.target):
        return None
    rows = method_call(part.iter)
    made = rows is not None and rows[1].attr == "items" and base_type(cx, rows[1].value) == JSONV
    return part.iter if made and isinstance(part.target, ast.Tuple) else None


def refiltered(cx: FnCtxt, e: ast.ListComp) -> Type | None:
    loop = e.generators[0]
    t = variable_place(cx, loop.iter)
    if type(t) is not ListT or not shared_items(t):
        return None
    place = f"$i{cx.fresh()}"
    pair = placed(ast.Tuple([store_name(place, e), loop.target], ast.Store()), e)
    counted = called("enumerate", [loop.iter], e)
    kept = placed(ast.ListComp(loaded(place, e), [ast.comprehension(pair, counted, loop.ifs, 0)]), e)
    cx.enter.expr(cx, kept, None, Mode.OWN)
    cx.enter.expr(cx, loop.iter, None, Mode.INOUT)
    cx.refilters[e] = kept
    return t


def infer_ListComp(cx: FnCtxt, e: ast.ListComp, expected: Type | None, use: Mode) -> Type:
    if e in cx.recut and (t := refiltered(cx, e)) is not None:
        return t
    rows = rows_of_any(cx, e)
    if rows is not None:
        cx.pinned.add(rows)
        return rewritten_call(cx, e, rows)
    whole = listed_whole(cx, e)
    if whole is not None:
        name = f"$c{cx.fresh()}"
        return gathered(cx, e, (name, Steps([Collect(name, whole, Gather.POUR, e)], e), Gather.LIST), None)
    return comprehension(cx, e, expected.elem if isinstance(expected, ListT) else None, Gather.LIST)


def as_list_text(e: ast.GeneratorExp) -> str:
    text = source_text(e)
    return f"[{text[1:-1]}]" if text.startswith("(") else f"list({text})"


def may_never_end(cx: FnCtxt, source: ast.expr) -> bool:
    if not isinstance(source, ast.Call):
        return False
    if calls_builtin(source, "zip"):
        return all(may_never_end(cx, a) for a in source.args)
    made = cx.funcs.get(called_name(source) or "")
    loops = [] if made is None else [n for n in own_nodes(made.node) if isinstance(n, ast.While)]
    return any(map(stops_while, loops)) or any(may_never_end(cx, a) for a in source.args)


def items_first(cx: FnCtxt, e: ast.GeneratorExp) -> Fix:
    if any(may_never_end(cx, loop.iter) for loop in e.generators):
        return help_only("write a loop that stops where it has enough, as what this reads may never end")
    return gathered_first(e, cx.errors.text_at(e), "[", f"make the items first, `{as_list_text(e)}`")


def infer_GeneratorExp(cx: FnCtxt, e: ast.GeneratorExp, expected: Type | None, use: Mode) -> Type:
    mode = cx.generators.get(e)
    if mode is None:
        raise error_at(
            e,
            Code.INVALID_CALL,
            "a generator expression can only be passed to sum, min, max, any, all, sorted, set, next or join",
            items_first(cx, e),
        )
    return comprehension(cx, e, expected.elem if isinstance(expected, ListT | SetT) else None, mode)


def infer_SetComp(cx: FnCtxt, e: ast.SetComp, expected: Type | None, use: Mode) -> Type:
    return comprehension(cx, e, expected.elem if isinstance(expected, SetT) else None, Gather.SET)


def infer_DictComp(cx: FnCtxt, e: ast.DictComp, expected: Type | None, use: Mode) -> Type:
    known = expected if isinstance(expected, DictT) else None
    table = copied_table(cx, e)
    if table is None:
        read_by_key(cx, e)
        return comprehension(cx, e, known, Gather.DICT)
    if use is Mode.READ and is_place(table) and shared_items(base_type(cx, table)):
        t = cx.enter.expr(cx, table, known, Mode.READ)
        cx.rewrites[e] = Rewrite(table)
        return t
    name = f"$c{cx.fresh()}"
    return gathered(cx, e, (name, Steps([Collect(name, table, Gather.MERGE, e)], e), Gather.DICT), known)


def is_mapping(cx: FnCtxt, t: Type) -> bool:
    return method_named(cx, t, "keys") is not None and method_named(cx, t, "__getitem__") is not None


def as_dict(cx: FnCtxt, value: ast.expr, t: Type) -> Fix | None:
    if not is_mapping(cx, t):
        return None
    text = f"dict({source_text(value)})"
    return Fix(f"make a dict of it: `{text}`", Applicability.SAFE, (replaced(value, text),))


def read_by_key(cx: FnCtxt, e: ast.DictComp) -> None:
    given = e.generators[0].iter
    made = isinstance(given, ast.Call | ast.BinOp) and not loop_only(given)
    if not turned_to_dict(cx, e) or not (made or is_place(given)):
        return
    t = iterated(cx, given) if made else base_type(cx, given)
    if not is_mapping(cx, t):
        return
    key = f"$k{cx.fresh()}"
    if made:
        e.generators.insert(0, each_of(f"$m{key}", placed(ast.List([given], ast.Load()), given), given))
        given = loaded(f"$m{key}", given)
        e.generators[1].iter = given
    e.generators[-1].target = store_name(key, e.key)
    e.generators[-1].iter = called_method(given, "keys", [], given)
    e.key = loaded(key, e.key)
    table, listed = cx.bindings.copied(given), t.rules.listed if isinstance(t, ClassT) else ""
    if listed:
        e.value = called_method(table, listed, [loaded(key, e.key)], e.value)
    else:
        e.value = placed(ast.Subscript(table, loaded(key, e.key), ast.Load()), e.value)


def turned_to_dict(cx: FnCtxt, e: ast.DictComp) -> bool:
    made = cx.taken.get(e.value.id) if isinstance(e.value, ast.Name) else None
    return made is not None and made.how is Taking.DICTS


def copied_table(cx: FnCtxt, e: ast.DictComp) -> ast.expr | None:
    if not turned_to_dict(cx, e):
        return None
    given = e.generators[0].iter
    if is_place(given) and base_type(cx, given) == JSONV:
        return called("$json_table", [given], given)
    kind = spread_kind(cx, given)
    source = given if loop_only(given) else held_by_result(cx, given)
    if cx.types.get(given) == JSONV:
        return called("$json_table", [given], given)
    return source if kind is DictT or spread_kind(cx, source) is DictT else None


def comprehension(cx: FnCtxt, e: Comprehension, elem: Type | None, mode: Gather) -> Type:
    if any(g.is_async for g in e.generators):
        raise error_at(e, Code.UNSUPPORTED_SYNTAX, "async comprehensions are not supported")
    name = f"$c{cx.fresh()}"
    if len(e.generators) == 1:
        copy_from_dying(cx, e)
        cx.taken_once[name] = set(plain_names(walk(e.generators[0].target))), e.generators[0].iter
    loop = comprehension_loop(e, name, mode, cx.at_most.get(e))
    return lending_in(cx, lent_parts(cx, e, mode), lambda: gathered(cx, e, (name, loop, mode), elem))


def copy_from_dying(cx: FnCtxt, e: Comprehension) -> None:
    view = viewed_result(e.generators[0].iter)
    if view is None or not isinstance(view.value, ast.Call):
        return
    names = {*plain_names(walk(e.generators[0].target))}
    copied_whole = dotted_name(view.value.func) == "copy.deepcopy"
    view.value = held_by_library(cx, view.value)
    held = base_type(cx, view.value)
    shared = isinstance(held, DictT) and bool(shared_items(held))
    if not (shared or (copied_whole and held == JSONV)) or is_variable_place(cx, view.value):
        return
    if isinstance(e, ast.DictComp):
        e.value = with_copies(e.value, names)
    else:
        e.elt = with_copies(e.elt, names)
    cx.taken = without_names(cx.taken, names)


def with_copies(made: ast.expr, names: set[str]) -> ast.expr:
    if isinstance(made, ast.Tuple):
        made.elts = [with_copies(part, names) for part in made.elts]
    return called(COPIED, [made], made) if isinstance(made, ast.Name) and made.id in names else made


def lending_in(cx: FnCtxt, parts: list[ast.expr], build: Callable[[], Type]) -> Type:
    names, held = cx.lenders, cx.lending
    cx.lenders, cx.lending = {*names, *(p.id for p in parts if isinstance(p, ast.Name))}, {*held, *parts}
    try:
        return build()
    finally:
        cx.lenders, cx.lending = names, held


def lent_parts(cx: FnCtxt, e: Comprehension, mode: Gather) -> list[ast.expr]:
    if e not in cx.viewable:
        return []
    if mode is Gather.LIST and isinstance(e, ast.ListComp):
        return leaves(e.elt)
    return leaves(e.value) if mode is Gather.DICT and isinstance(e, ast.DictComp) else []


def gathered(cx: FnCtxt, e: ast.expr, made: tuple[str, ast.stmt, Gather], elem: Type | None) -> Type:
    name, steps, mode = made
    cx.collected[name] = COLLECTED.get(mode, elem)
    cx.strict += 1
    try:
        cx.enter.stmt(cx, steps)
    finally:
        cx.strict -= 1
    t = cx.collected.pop(name)
    assert t is not None
    if mode is Gather.SET and isinstance(e, ast.SetComp):
        require_key(cx, e.elt, t, SetT, e)
    result = ListT(t) if mode is Gather.LIST else set_type(t, e) if mode is Gather.SET else t
    kind = Kind.GATHER if name in cx.lent_gathers else Kind.LOCAL
    cx.define_local(name, accumulator(mode, result), source_text(e), kind)
    cx.comprehensions[e] = made
    return result


def stmt_Steps(cx: FnCtxt, s: Steps) -> None:
    end = block(cx, s.body)
    cx.narrowed = cx.narrowed if end is None else end


def spread(cx: FnCtxt, e: ast.List | ast.Set | ast.Dict, elem: Type | None, mode: Gather) -> Type:
    name = f"$c{cx.fresh()}"
    if isinstance(e, ast.Dict):
        body = [spread_entry(name, k, v) for k, v in zip(e.keys, e.values, strict=True)]
    else:
        body = [spread_item(cx, name, part, mode) for part in e.elts]
    return gathered(cx, e, (name, Steps(body, e), mode), elem)


def spread_entry(name: str, key: ast.expr | None, value: ast.expr) -> ast.stmt:
    if key is None:
        return Collect(name, value, Gather.MERGE, value)
    return Collect(name, placed(ast.Tuple([key, value], ast.Load()), key), Gather.DICT, key)


def spread_item(cx: FnCtxt, name: str, part: ast.expr, mode: Gather) -> ast.stmt:
    if not isinstance(part, ast.Starred):
        return Collect(name, part, mode, part)
    value = part.value
    if isinstance(value, ast.GeneratorExp):
        value = placed(ast.ListComp(value.elt, value.generators), value)
    whole = SPREAD_WHOLE.get(spread_kind(cx, value))
    if whole is not None and whole in SPREAD_INTO[mode]:
        return Collect(name, value, whole, part)
    item = starred_item(cx, part, value)
    add = Collect(name, loaded(item, part), mode, part)
    return placed(ast.For(store_name(item, part), value, [add], []), part)


def starred_item(cx: FnCtxt, part: ast.AST, value: ast.expr) -> str:
    item = f"$s{cx.fresh()}"
    cx.taken |= {item: taken_from(part, value, Taking.LISTS)}
    return item


def spread_kind(cx: FnCtxt, value: ast.expr) -> type | None:
    if isinstance(value, ast.Tuple) or loop_only(value) or named(value, cx.enums):
        return None
    t = iterated(cx, value)
    cx.prechecked.add(value)
    return type(t)


def unite(cx: FnCtxt, s: Collect) -> None:
    prior, t = cx.collected[s.target], iterated(cx, s.value)
    elem = item_type(t)
    if prior is None or (elem == prior and fits(elem, prior)):
        cx.collected[s.target] = prior or elem
        cx.uses[s.value] = Mode.READ
        return
    s.value = item_by_item(cx, s)
    cx.enter.expr(cx, s.value, ListT(prior), Mode.READ)


def item_by_item(cx: FnCtxt, s: Collect) -> ast.ListComp:
    item = starred_item(cx, s, s.value)
    loop = [each_of(item, s.value, s)]
    return placed(ast.ListComp(loaded(item, s), loop), s)


def entry_by_entry(cx: FnCtxt, s: Collect) -> ast.DictComp:
    key, value = starred_item(cx, s, s.value), starred_item(cx, s, s.value)
    pair = stored_pair(key, value, s)
    entries = placed(ast.Call(placed(ast.Attribute(s.value, "items", ast.Load()), s), [], []), s)
    loop = [ast.comprehension(pair, entries, [], 0)]
    return placed(ast.DictComp(loaded(key, s), loaded(value, s), loop), s)


def pour(cx: FnCtxt, s: Collect) -> None:
    prior = cx.collected[s.target]
    merge = s.mode is Gather.MERGE
    t = iterated(cx, s.value)
    if merge and t == JSONV:
        s.value = called("$json_entries", [s.value], s.value)
        t = iterated(cx, s.value)
    if merge and isinstance(t, DictT):
        elem: Type = t
    elif not merge and isinstance(t, ListT) and not isinstance(t, VarTupleT):
        elem = t.elem
    else:
        what = "`**` takes a dict" if merge else "`*` takes a list"
        fix = as_dict(cx, s.value, t) if merge else None
        raise error_at(s, Code.INVALID_ARGUMENT_TYPE, f"{what}, got {show(t)}", fix)
    if prior is not None and (elem != prior or not fits(elem, prior)):
        if not fits_by_entry(prior, elem):
            message = f"items must share one type, got {show(prior)} and {show(elem)}"
            raise error_at(s, Code.MISMATCHED_TYPES, message, any_entries(cx, s.value, prior, elem) if merge else None)
        s.value = entry_by_entry(cx, s) if merge else item_by_item(cx, s)
        cx.enter.expr(cx, s.value, prior if merge else ListT(prior), Mode.OWN)
        return
    cx.collected[s.target] = prior or elem
    s.value = read_as_lent(cx, s.value, t)
    if shared_items(t) and any(lent_value(cx, part) for part in leaves(s.value)):
        s.value = cx.bindings.copied(s.value)
        cx.enter.expr(cx, s.value, t, Mode.OWN)
    lent = not shared_items(t) or is_variable_place(cx, s.value)
    cx.uses[s.value] = Mode.READ if lent else Mode.OWN
    if lent:
        marked = f"{'**' if merge else '*'}{source_text(s.value)}"
        copied_items(t, s, f"`{marked if stands_for(s) is stands_for(s.value) else source_text(s)}`")


def stmt_Collect(cx: FnCtxt, s: Collect) -> None:
    if s.mode in (Gather.POUR, Gather.MERGE):
        pour(cx, s)
        return
    if s.mode is Gather.UNITE:
        unite(cx, s)
        return
    if s.mode is Gather.JOIN:
        t = cx.enter.expr(cx, s.value, STR, Mode.READ)
        if t != STR:
            raise error_at(
                s.value, Code.INVALID_ARGUMENT_TYPE, f"`join` takes str items, got {show(t)}", held_help(cx, s.value, t)
            )
        return
    if s.mode in FOLDED:
        t = cx.enter.expr(cx, s.value, None, Mode.READ)
        if s.mode is Gather.SUM and t == BOOL:
            s.value = called("int", [s.value], s.value)
            t = cx.enter.expr(cx, s.value, None, Mode.READ)
        reduced_item(cx, s.value, s.mode.value, t)
        cx.collected[s.target] = t
        return
    if s.mode not in GATHERED:
        cx.enter.condition(cx, s.value)
        return
    if s.mode is Gather.DICT:
        collect_entry(cx, s)
        return
    prior = cx.collected[s.target]
    t = collected_item(cx, s, prior)
    if prior is not None and t != prior:
        raise error_at(s.value, Code.MISMATCHED_TYPES, f"items must share one type, got {show(prior)} and {show(t)}")
    cx.collected[s.target] = t


def collected_item(cx: FnCtxt, s: Collect, prior: Type | None) -> Type:
    lent = lent_item(cx, s, s.value, prior) if s.mode is Gather.LIST and prior != JSONV else None
    return item_value(cx, s.value, prior) if lent is None else lent


def stays_lent(cx: FnCtxt, part: ast.expr) -> bool:
    if part in cx.lent_places:
        return True
    return not looped_any(cx, part) and lendable_part(cx, part) and not is_opened(cx, part)


def lent_item(cx: FnCtxt, s: Collect, value: ast.expr, prior: Type | None = None) -> Type | None:
    parts = leaves(value)
    if not cx.lending.issuperset(parts) or not all(each_leaf(cx, value, partial(stays_lent, cx))):
        return None
    if prior is not None and any(base_type(cx, part) == JSONV for part in parts):
        return None
    if any(dies_with_item(cx, s, p) for p in parts):
        return copied_out(cx, s, value)
    cx.lent_items.add(value)
    cx.lent_gathers.add(s.target)
    return lent_type(cx, value)


def copied_out(cx: FnCtxt, s: Collect, value: ast.expr) -> Type:
    made = called(COPIED, [value], value)
    if s.mode is Gather.DICT:
        s.parts()[-1] = made
    else:
        s.value = made
    return item_value(cx, made, None)


def dies_with_item(cx: FnCtxt, s: Collect, part: ast.expr) -> bool:
    root = access_path(part)[0]
    names, source = cx.taken_once.get(s.target, (set(), root))
    if not isinstance(root, ast.Name) or root.id not in names:
        return False
    var = named_variable(cx, root)
    if var is None or var.kind is not Kind.LOOP:
        return var is not None and var.kind is Kind.LOCAL
    lent = source in cx.lookups or lent_value(cx, source)
    return isinstance(source, ast.Call) and isinstance(cx.types.get(source), ListT) and not lent


def lent_type(cx: FnCtxt, value: ast.expr) -> Type:
    if not isinstance(value, ast.IfExp):
        return cx.enter.expr(cx, value, None, Mode.READ)
    found = set(each_branch(cx, value, partial(lent_type, cx)))
    if len(found) != 1:
        raise error_at(value, Code.MISMATCHED_TYPES, f"{sides(value)} must have one type")
    cx.types[value], cx.uses[value] = next(iter(found)), Mode.READ
    return cx.types[value]


def collect_entry(cx: FnCtxt, s: Collect) -> None:
    key, value = s.parts()
    prior = cx.collected[s.target]
    assert prior is None or isinstance(prior, DictT)
    k = cx.enter.expr(cx, key, None if prior is None else prior.key, Mode.READ)
    wanted = None if prior is None else prior.value
    lent = lent_item(cx, s, value, wanted) if wanted != JSONV else None
    held = item_value(cx, value, wanted) if lent is None else lent
    require_key(cx, key, k, whole=lambda known: DictT(known, held))
    t = dict_type(k, held, key)
    if prior is not None and t != prior:
        message = f"entries must share one type, got {show(prior)} and {show(t)}"
        raise error_at(s.value, Code.MISMATCHED_TYPES, message, any_entries(cx, value, prior, t))
    cx.collected[s.target] = t


EMPTY_TUPLE = "annotate where it goes as a tuple of any length, like `parts: tuple[int, ...] = ()`"


def infer_Tuple(cx: FnCtxt, e: ast.Tuple, expected: Type | None, use: Mode) -> Type:
    if isinstance(expected, VarTupleT):
        return VarTupleT(list_literal(cx, e, expected).elem)
    if not e.elts:
        raise error_at(e, Code.UNSUPPORTED_SYNTAX, "the type of `()` is not known here", help_only(EMPTY_TUPLE))
    known = expected.elems if isinstance(expected, TupleT) and len(expected.elems) == len(e.elts) else None
    ends_in_none = any(map(is_none, e.elts)) and not is_none(e.elts[0])
    hints = known or [None if ends_in_none else with_nones(cx, e.elts)] * len(e.elts)
    return TupleT(tuple(item_value(cx, el, hint) for el, hint in zip(e.elts, hints, strict=True)))


def untyped_empty(cx: FnCtxt, e: ast.expr, expected: Type | None, shown: tuple[str, str, str]) -> CompileError:
    kind, literal, example = shown
    fix = empties_fix(cx, e) or as_any(cx, e)
    if fix is None and isinstance(expected, KNOWN) and expected not in UNKNOWN:
        advice = help_only(f"write {show(expected)} here, or give the place it goes to the type of the {kind}")
        message = f"`{literal}` is a {kind}, where {show(expected)} is wanted"
        return error_at(e, Code.MISMATCHED_TYPES, message, advice)
    annotated = help_only(f"annotate it like `{example}`")
    return error_at(e, Code.MISSING_ANNOTATION, f"cannot infer the type of `{literal}`", fix or annotated)


def infer_List(cx: FnCtxt, e: ast.List, expected: Type | None, use: Mode) -> Type:
    elem = expected.elem if isinstance(expected, ListT) else None
    if starred(e.elts):
        return spread(cx, e, elem, Gather.LIST)
    if borrows_every_item(cx, e):
        return lending_in(cx, all_leaves(e.elts), lambda: spread(cx, e, elem, Gather.LIST))
    return list_literal(cx, e, expected)


def borrows_every_item(cx: FnCtxt, e: ast.List) -> bool:
    lent = (each_leaf(cx, item, partial(lendable_part, cx)) for item in e.elts)
    return e in cx.viewable and bool(e.elts) and all(map(all, lent))


def beside_nones(cx: FnCtxt, e: ast.Dict) -> Type | None:
    ends_in_none = any(map(is_none, e.values)) and not is_none(e.values[0])
    return None if ends_in_none and text_keys(e) else with_nones(cx, e.values)


def infer_Dict(cx: FnCtxt, e: ast.Dict, expected: Type | None, use: Mode) -> Type:
    typed = typed_display(cx, e, expected, use)
    if typed is not None:
        return typed
    if not e.keys:
        if not isinstance(expected, DictT):
            raise untyped_empty(cx, e, expected, ("dict", "{}", "d: dict[str, int] = {}"))
        return expected
    if None in e.keys:
        return spread_entries(cx, e, expected if isinstance(expected, DictT) else None)
    key_t = expected.key if isinstance(expected, DictT) else of_differing_lengths(cx, e.keys) or beside_none(cx, e.keys)
    value_t = expected.value if isinstance(expected, DictT) else beside_nones(cx, e)
    for k, v in zip(e.keys, e.values, strict=True):
        assert k is not None
        key_t = literal_part(cx, k, key_t, "keys")
        require_key(cx, k, key_t)
        t = item_value(cx, v, value_t)
        wider = None if value_t is None or expected is not None else value_joined(cx, v, value_t, t)
        if wider is not None:
            return infer_Dict(cx, e, DictT(key_t, wider), use)
        if value_t is not None:
            one_type(cx, e, v, (value_t, t), "dict values")
        value_t = t
    assert key_t is not None and value_t is not None
    return dict_type(key_t, value_t, e)


def spread_entries(cx: FnCtxt, e: ast.Dict, expected: DictT | None) -> Type:
    try:
        return spread(cx, e, expected, Gather.DICT)
    except CompileError:
        wider = optional_entries(cx, e) if expected is None else None
        if wider is None:
            raise
    return spread(cx, e, wider, Gather.DICT)


def optional_entries(cx: FnCtxt, e: ast.Dict) -> DictT | None:
    if any(k is not None and string_literal(k) is None for k in e.keys):
        return None
    found: list[Type] = []
    with suppress(CompileError):
        for k, v in zip(e.keys, e.values, strict=True):
            t = iterated(cx, v) if k is None else DictT(STR, item_value(cx, v, None))
            if not isinstance(t, DictT) or t.key != STR:
                return None
            found.append(t.value)
    values = list(dict.fromkeys(found))
    wider = optional_of(values[0], values[1]) if len(found) == len(e.keys) and len(values) == 2 else None
    return None if wider is None else DictT(STR, wider)


def any_entries(cx: FnCtxt, e: ast.expr, prior: Type, given: Type) -> Fix | None:
    by_text = all(isinstance(t, DictT) and t.key == STR for t in (prior, given))
    return as_any(cx, e) if by_text else None


def fits_by_entry(prior: Type, given: Type) -> bool:
    if held_any(prior) == JSONV:
        return True
    tables = isinstance(prior, DictT) and isinstance(given, DictT) and prior.key == given.key
    return tables and held_any(prior) == OptT(held_any(given))


def of_differing_lengths(cx: FnCtxt, items: Sequence[ast.expr | None]) -> Type | None:
    tuples = [item.elts for item in items if isinstance(item, ast.Tuple)]
    if len(tuples) != len(items) or len({len(parts) for parts in tuples}) < 2:
        return None
    parts = [part for held in tuples for part in held]
    if not all(isinstance(part, ast.Constant) for part in parts):
        return None
    types = {cx.enter.expr(cx, part, None, Mode.READ) for part in parts}
    return VarTupleT(types.pop()) if len(types) == 1 else None


def shared_type(cx: FnCtxt, items: Sequence[ast.expr]) -> Type | None:
    return of_differing_lengths(cx, items) or with_nones(cx, items)


def beside_none(cx: FnCtxt, items: Sequence[ast.expr | None]) -> Type | None:
    others = [item for item in items if item is not None and not is_none(item)]
    if len(others) in (0, len(items)):
        return None
    held = item_value(cx, others[0], None)
    return held if held == JSONV or isinstance(held, OptT) else OptT(held)


def with_nones(cx: FnCtxt, items: Sequence[ast.expr]) -> Type | None:
    if any(map(is_none, items)):
        return beside_none(cx, items)
    rows = [item.elts for item in items if isinstance(item, ast.Tuple) and not starred(item.elts)]
    if len(rows) != len(items) or len({len(row) for row in rows}) != 1:
        return None
    columns = [[part for part in column if not is_none(part)] for column in zip(*rows, strict=True)]
    if not all(columns) or all(len(column) == len(rows) for column in columns):
        return None
    held = [item_value(cx, column[0], None) for column in columns]
    lacks = [len(column) < len(rows) and not isinstance(t, OptT) for column, t in zip(columns, held, strict=True)]
    return TupleT(tuple(OptT(t) if lack else t for t, lack in zip(held, lacks, strict=True)))


def literal_part(cx: FnCtxt, e: ast.expr, expected: Type | None, what: str) -> Type:
    t = item_value(cx, e, expected)
    if expected is not None:
        one_type(cx, e, e, (expected, t), f"dict {what}")
    return t


def beside(display: ast.expr, e: ast.expr) -> Sequence[ast.expr]:
    if isinstance(display, ast.Dict) and isinstance(e, ast.Tuple):
        return display.values
    return display.elts if isinstance(display, ast.List | ast.Tuple | ast.Set) and display is not e else [e]


def made_floats(cx: FnCtxt, display: ast.expr, e: ast.expr, kinds: tuple[Type, Type]) -> Fix | None:
    items = beside(display, e)
    if {present(t) for t in kinds} == {INT, FLOAT}:
        return floats_in_display(cx, display, items)
    rows = [item for item in items if isinstance(item, ast.Tuple)]
    one, other = (t.elems if type(t) is TupleT else () for t in kinds)
    if len(rows) != len(items) or not one or {len(other), *(len(row.elts) for row in rows)} != {len(one)}:
        return None
    apart = [i for i, pair in enumerate(zip(one, other, strict=True)) if pair[0] != pair[1]]
    numbers = all({present(one[i]), present(other[i])} == {INT, FLOAT} for i in apart)
    return floats_in_rows(cx, rows, apart) if numbers else None


def one_type(cx: FnCtxt, display: ast.expr, e: ast.expr, kinds: tuple[Type, Type], what: str) -> None:
    expected, t = kinds
    if t != expected:
        message = f"{what} must share one type, got {show(expected)} and {show(t)}"
        fix = made_floats(cx, display, e, kinds) or converted_fix(e, t, expected)
        raise error_at(e, Code.MISMATCHED_TYPES, message, fix or held_item(cx, e, t, expected) or as_any(cx, e))


def held_item(cx: FnCtxt, e: ast.expr, t: Type, expected: Type) -> Fix | None:
    return held_help(cx, e, t) if isinstance(t, OptT) and t.inner == expected else None


def infer_Set(cx: FnCtxt, e: ast.Set, expected: Type | None, use: Mode) -> Type:
    elem = expected.elem if isinstance(expected, SetT) else shared_type(cx, e.elts)
    if starred(e.elts):
        return spread(cx, e, elem, Gather.SET)
    for el in e.elts:
        t = item_value(cx, el, elem)
        if elem is not None:
            one_type(cx, e, el, (elem, t), "set items")
        elem = t
    assert elem is not None
    return set_type(elem, e)


def list_literal(cx: FnCtxt, e: ast.List | ast.Tuple, expected: Type | None) -> ListT:
    if not e.elts:
        if not isinstance(expected, ListT):
            raise untyped_empty(cx, e, expected, ("list", "[]", "xs: list[int] = []"))
        return expected
    elem = expected.elem if isinstance(expected, ListT) else shared_type(cx, e.elts)
    kind = "tuple items" if isinstance(e, ast.Tuple) else "list elements"
    start = item_value(cx, e.elts[0], elem)
    known = elem is not None and (converted_fix(e.elts[0], start, elem) or held_item(cx, e.elts[0], start, elem))
    first = elem if elem is not None and known else start
    for el in e.elts:
        t = start if el is e.elts[0] else item_value(cx, el, first)
        wider = value_joined(cx, el, first, t) if expected is None else None
        if wider is not None:
            return list_literal(cx, e, ListT(wider))
        one_type(cx, e, el, (first, t), kind)
    return ListT(first)
