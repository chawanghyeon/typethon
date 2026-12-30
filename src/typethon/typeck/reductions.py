import ast
from typing import TypeGuard

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    Applicability,
    Fix,
    argument_added,
    error_at,
    help_only,
    inserted,
    of_file,
    replaced,
    span_of,
    written_after,
    written_before,
)
from typethon.lowering.key_arguments import NOT_A_KEY
from typethon.middle.conversions import REDUCIBLE
from typethon.middle.intrinsic import Intrinsic
from typethon.middle.program import Gather, Keyed
from typethon.middle.shared_copies import copied_items
from typethon.middle.special import family
from typethon.middle.types import (
    BOOL,
    FLOAT,
    INT,
    JSONV,
    NONE,
    OF_LIBRARY,
    ORDER_KINDS,
    ORDERED,
    ClassT,
    DictT,
    DynT,
    Kind,
    ListT,
    Mode,
    TupleT,
    Type,
    extreme_item,
    lendable_type,
    listed_item,
    ordered,
    prim_names,
    shared_items,
    show,
    summed,
)
from typethon.syntax.astutil import placed, source_text, stands_for
from typethon.syntax.calls import called_name, method_call, starred, viewed_result
from typethon.syntax.expressions import access_path, is_place, named, same_expression
from typethon.syntax.new_nodes import called, loaded
from typethon.syntax.rebinding import end
from typethon.syntax.unconditional import kept_before
from typethon.typeck.any_lending import holds_any, read_as_lent
from typethon.typeck.item_evidence import item_type_shown, items_shown, number_default
from typethon.typeck.iteration import iterated, listed_over, loopable, looped_argument
from typethon.typeck.library_objects import held_by_library, held_by_result
from typethon.typeck.lineage import made_by_library, method_named, orders_by_user, orders_objects
from typethon.typeck.method_calls import base_type
from typethon.typeck.places import gathers_lent, is_variable_place, variable_place
from typethon.typeck.returns import lent_value
from typethon.typeck.shown import plain_class
from typethon.typeck.state import FnCtxt
from typethon.typeck.typed_reads import converted_here, typed_first

REDUCED = {"any": Intrinsic.ANY_OF, "all": Intrinsic.ALL_OF, "min": Intrinsic.MIN_OF, "max": Intrinsic.MAX_OF}
DEFAULTED = {"min": Intrinsic.MIN_OR, "max": Intrinsic.MAX_OR}
KEYED_TARGETS = {
    "sorted": Intrinsic.SORTED_BY,
    "min": Intrinsic.MIN_BY,
    "max": Intrinsic.MAX_BY,
}
KEYED_INDEXES = {"min": Intrinsic.MIN_AT, "max": Intrinsic.MAX_AT}


def viewed_table(source: ast.expr) -> ast.expr:
    written = stands_for(source)
    viewed = method_call(written) if isinstance(written, ast.expr) else None
    if viewed is None or viewed[1].attr not in ("items", "values"):
        return source
    read = method_call(source.generators[0].iter if isinstance(source, ast.ListComp) else source)
    return viewed[1].value if read is None or read[1].attr != viewed[1].attr else read[1].value


def still_held(cx: FnCtxt, source: ast.expr) -> bool:
    holder = viewed_table(source)
    return is_variable_place(cx, holder) or lent_value(cx, holder)


def reduce_call(cx: FnCtxt, e: ast.Call, name: str) -> Type:
    if not e.args or len(e.args) > (2 if name == "sum" else 1):
        raise error_at(e, Code.INVALID_ARGUMENTS, f"`{name}` takes one list or generator")
    if name == "sorted":
        refuse_unnamed(cx, e.args[0])
        return (entries_in_order(cx, e) if e in cx.viewable else None) or sorted_call(cx, e)
    mode = Gather(name)
    given = gathered_items(cx, e, mode)
    listed = not isinstance(e.args[0], ast.GeneratorExp)
    item = listed_item(given, listed)
    if name == "sum" and item == BOOL:
        looped_argument(cx, e, given, mode)
        return reduce_call(cx, e, name)
    if name == "sum":
        return sum_start(cx, e, item)
    if name in ("any", "all") and item != BOOL:
        return truths_reduced(cx, e, name, given, mode)
    reduced_item(cx, e, name, item)
    if listed:
        cx.calls[e] = REDUCED[name]
    return BOOL if name in ("any", "all") else item


def gathered_items(cx: FnCtxt, e: ast.Call, mode: Gather) -> Type:
    source = e.args[0]
    if isinstance(source, ast.GeneratorExp):
        cx.generators[source] = mode
        return iterated(cx, source)
    given = iterated(cx, source)
    return given if isinstance(given, ListT) else read_one_by_one(cx, e, given, mode)


def read_one_by_one(cx: FnCtxt, e: ast.Call, given: Type, mode: Gather) -> Type:
    return cx.enter.expr(cx, looped_argument(cx, e, given, mode), None, Mode.READ)


def sorted_call(cx: FnCtxt, e: ast.Call) -> Type:
    source = e.args[0]
    if isinstance(source, ast.GeneratorExp):
        cx.generators[source] = Gather.LIST
    given = iterated(cx, source)
    viewed = viewed_in_order(cx, e, given) if e in cx.viewable else None
    if viewed is not None:
        return viewed
    if not isinstance(given, ListT) and not isinstance(source, ast.GeneratorExp):
        given = read_one_by_one(cx, e, given, Gather.LIST)
    assert isinstance(given, ListT)
    if e.args[0] is source:
        source = e.args[0] = read_as_lent(cx, source, given, Mode.READ)
    sort_order(cx, e, given, "sorted", [e.args[0]])
    copied_when_held(cx, e, source, given)
    return ListT(given.elem)


def copied_when_held(cx: FnCtxt, e: ast.Call, source: ast.expr, t: ListT) -> None:
    if still_held(cx, source):
        copied_items(t, e, "`sorted`")


def refuse_unnamed(cx: FnCtxt, source: ast.expr) -> None:
    view = viewed_result(source.generators[0].iter if pairs_listed(source) else source)
    if view is None:
        return
    table = view.value
    held = held_by_result(cx, table)
    if held is table or not shared_items(cx.enter.expr(cx, held, None, Mode.READ)):
        return
    kept = kept_before(cx.errors.text_at(table), table, "table")
    edits = (
        ()
        if kept is None
        else (of_file(inserted(kept[0].lineno, kept[2]), span_of(table).file), replaced(table, kept[1]))
    )
    text = source_text(table)
    sure = Applicability.SAFE if edits else Applicability.DISPLAY
    fix = Fix(f"give it a name on the line before: `table = {text}`", sure, edits)
    message = f"`sorted` hands out items of `{text}`, which has no name and ends with its statement"
    raise error_at(table, Code.MOVE_OUT_OF_BORROW, message, fix)


def entries_in_order(cx: FnCtxt, e: ast.Call) -> Type | None:
    entries = entries_viewed(cx, e.args[0])
    if entries is None:
        return None
    e.args[0], listed = entries
    cx.lent_items.add(e)
    sort_order(cx, e, listed, "sorted", [e.args[0]])
    return listed


def viewed_in_order(cx: FnCtxt, e: ast.Call, given: Type) -> Type | None:
    source = e.args[0]
    if not isinstance(given, ListT):
        if not still_held(cx, source):
            return None
        source = lent_list(cx, source, given)
        given = cx.enter.expr(cx, source, None, Mode.OWN)
    assert isinstance(given, ListT)
    if sorted_view(cx, e, source, given) is Kind.LOCAL:
        return None
    e.args[0] = source
    sort_order(cx, e, given, "sorted", [source])
    return ListT(given.elem)


def entries_viewed(cx: FnCtxt, source: ast.expr) -> tuple[ast.Call, ListT] | None:
    call = method_call(source.generators[0].iter if pairs_listed(source) else source)
    if call is None or call[1].attr != "items" or call[0].args:
        return None
    held = held_by_library(cx, call[1].value)
    t = variable_place(cx, held) if is_place(held) else None
    if not isinstance(t, DictT) or not shared_items(t) or not lendable_type(t.value):
        return None
    call[1].value = held
    cx.enter.expr(cx, held, None, Mode.READ)
    listed = ListT(TupleT((t.key, t.value)))
    cx.types[call[0]], cx.uses[call[0]] = listed, Mode.READ
    return call[0], listed


def pairs_listed(source: ast.expr) -> TypeGuard[ast.ListComp]:
    if not isinstance(source, ast.ListComp) or not isinstance(source.elt, ast.Tuple) or len(source.generators) != 1:
        return False
    loop = source.generators[0]
    return not loop.ifs and same_expression(source.elt, loop.target) and isinstance(loop.target, ast.Tuple)


def lent_list(cx: FnCtxt, source: ast.expr, t: Type) -> ast.ListComp:
    listed = placed(listed_over(cx, source, t, "sorted"), source)
    cx.viewable.add(listed)
    return listed


def truths_reduced(cx: FnCtxt, e: ast.Call, name: str, given: Type, mode: Gather) -> Type:
    source = e.args[0]
    made = source if isinstance(source, ast.GeneratorExp) else looped_argument(cx, e, given, mode)
    made.elt = called("bool", [made.elt], made.elt)
    return reduce_call(cx, e, name)


def extreme(cx: FnCtxt, e: ast.Call, name: str) -> Type:
    for kw in e.keywords:
        if kw.arg != "default":
            raise error_at(kw.value, Code.INVALID_ARGUMENTS, f"`{name}` takes only the `key` or the `default` keyword")
    elem = reduce_call(cx, e, name)
    for kw in e.keywords:
        if cx.enter.expr(cx, kw.value, elem, Mode.OWN) != elem:
            raise error_at(
                kw.value,
                Code.INVALID_ARGUMENT_TYPE,
                f"the default of `{name}` must be {show(elem)}, the type of its items",
            )
        cx.calls[e] = DEFAULTED[name]
        cx.arguments[e] = [e.args[0], kw.value]
    return elem


def start_fix(e: ast.Call, start: str) -> Fix:
    items = e.args[0]
    alone = end(items) == end(e)
    edits = [written_after(items, f", {start})") if alone else argument_added(e, start)]
    if alone:
        edits.append(written_before(items, "("))
    return Fix(f"give the start: `{start}`", Applicability.UNSAFE, tuple(edits))


def sum_start(cx: FnCtxt, e: ast.Call, elem: Type) -> Type:
    reduced_item(cx, e, "sum", elem)
    use = Mode.OWN if isinstance(e.args[0], ast.GeneratorExp) else Mode.READ
    if len(e.args) == 2 and cx.enter.expr(cx, e.args[1], elem, use) != elem:
        raise error_at(e.args[1], Code.INVALID_ARGUMENT_TYPE, f"the start of this sum must be {show(elem)}")
    if len(e.args) == 1 and elem != INT:
        start = "0.0" if elem == FLOAT else f"{show(elem)}(0)"
        raise error_at(
            e,
            Code.INVALID_ARGUMENT_TYPE,
            f"a {show(elem)} sum needs a start, like `sum(xs, {start})`; CPython gives the int 0 for no items",
            start_fix(e, start),
        )
    return elem


KEY_OF_ITEM = "give `key=` a function that returns a number or a text of each item"
PICKED = f"{KEY_OF_ITEM}, or keep the best item in a loop"
CANNOT_CHANGE = f"{prim_names(ORDERED)}, {OF_LIBRARY}, or a tuple of them"


def reduced_item(cx: FnCtxt, node: ast.expr, name: str, t: Type) -> None:
    if name in ("min", "max"):
        if not extreme_item(t):
            text = f"`{name}` without `key=` takes items that are {CANNOT_CHANGE}; got {show(t)}"
            fix = converted_help(cx, node, "item") if t == JSONV else itself_as_key(cx, node, t)
            raise error_at(node, Code.INVALID_ARGUMENT_TYPE, text, fix)
        return
    allowed = REDUCIBLE[name]
    if t not in allowed and not (summed(t) and name == "sum"):
        text = f"`{name}` takes {' or '.join(map(show, allowed))} items, got {show(t)}"
        fix = converted_help(cx, node, "number") if t == JSONV else None
        raise error_at(node, Code.INVALID_ARGUMENT_TYPE, text, fix)


def itself_as_key(cx: FnCtxt, node: ast.expr, t: Type) -> Fix:
    objects = orders_by_user(cx, t) or orders_with_objects(cx, t, node)
    if not objects or not isinstance(node, ast.Call) or not is_place(node.args[0]):
        return help_only(PICKED)
    advice = "compare the objects by a key that is the item itself: `key=lambda item: item`"
    return Fix(advice, Applicability.SAFE, (argument_added(node, "key=lambda item: item"),))


def converted_help(cx: FnCtxt, node: ast.expr, what: str) -> Fix:
    whole = isinstance(node, ast.Call) and named(node.func, ("sum", "min", "max"))
    source = node.args[0] if isinstance(node, ast.Call) and whole else node
    made_here = isinstance(source, ast.ListComp | ast.GeneratorExp)
    if whole and not made_here:
        return typed_items(cx, source)
    read = source.elt if isinstance(source, ast.ListComp | ast.GeneratorExp) else source
    made = read_as_shown(cx, read, what)
    if made is not None:
        return made
    return help_only(f"say what each {what} is, as `int({source_text(read)})`, which checks the value")


def read_as_shown(cx: FnCtxt, read: ast.expr, what: str) -> Fix | None:
    shown = item_type_shown(cx, read)
    if what == "item":
        return None if shown is None else converted_here(cx, read, shown)
    if shown is None and what == "key" and number_default(cx, read):
        shown = FLOAT
    return None if shown is None else converted_here(cx, read, INT if shown == BOOL else shown)


def typed_items(cx: FnCtxt, items: ast.expr) -> Fix:
    shown = items_shown(cx, items)
    if shown is not None:
        return typed_first(cx, items, ListT(shown))
    typed = "values: list[float]" if not isinstance(items, ast.Name) else f"{source_text(items)}: list[float]"
    return help_only(f"keep the list in a typed variable, as `{typed}`, which checks each item")


def key_help(cx: FnCtxt, keys: ast.ListComp, elem: Type) -> Fix | None:
    if elem == JSONV:
        return converted_help(cx, keys, "key")
    parts = keys.elt.elts if isinstance(keys.elt, ast.Tuple) else []
    unknown = [part for part in parts if cx.types.get(part) == JSONV]
    if not unknown:
        return None
    made = [fix for part in unknown if (fix := read_as_shown(cx, part, "key")) is not None]
    if len(made) != len(unknown):
        texts = " and ".join(f"`{source_text(part)}`" for part in unknown)
        return help_only(f"say what {texts} of the key is, with `int(...)`, `float(...)` or `str(...)` around it")
    if len(made) == 1:
        return made[0]
    edits = tuple(edit for fix in made for edit in fix.edits)
    return Fix("; ".join(fix.message for fix in made), Applicability.UNSAFE, edits)


def sorted_whole(listed: ast.expr) -> ast.expr | None:
    if not isinstance(listed, ast.ListComp):
        return listed
    made, loop = listed.elt, listed.generators[0]
    if len(listed.generators) > 1 or not isinstance(made, ast.Tuple) or not isinstance(loop.target, ast.Tuple):
        return None
    key = made.elts[0]
    read = key.args[0] if isinstance(key, ast.Call) and called_name(key) == "$native_copy" else key
    return loop.iter if same_expression([read], loop.target.elts[:1]) else None


def keys_differ(cx: FnCtxt, table: ast.expr) -> bool:
    t = base_type(cx, table)
    if not isinstance(t, ClassT | DynT) or t == JSONV:
        return isinstance(t, DictT) or t == JSONV
    return made_by_library(cx, t.name) or (t.name in cx.classes and cx.classes[t.name].typed)


def by_first(cx: FnCtxt, e: ast.Call, items: Type) -> Fix | None:
    pair = items.elem if isinstance(items, ListT) else None
    read = sorted_whole(e.args[0])
    method = None if read is None else method_call(read)
    if method is None or method[1].attr != "items" or any(kw.arg == "key" for kw in e.keywords):
        return None
    if not isinstance(pair, TupleT) or not ordered(pair.elems[0]):
        return None
    if not keys_differ(cx, method[1].value):
        return help_only(KEY_OF_ITEM)
    advice = "the keys differ, so CPython compares only them: `key=lambda item: item[0]`"
    return Fix(advice, Applicability.SAFE, (argument_added(e, "key=lambda item: item[0]"),))


def reject_mixed_order(cx: FnCtxt, e: ast.Call, items: Type, what: str) -> None:
    held = items.elem if isinstance(items, ListT) else None
    if not isinstance(held, DynT) or method_named(cx, held, "__lt__") is None:
        return
    below = [f"`{name}`" for name in family(cx.classes, held) if name != held.name]
    if below:
        raise error_at(
            e,
            Code.SUBCLASS_AS_BASE,
            f"`{what}` compares objects of one class, and a {show(items)} may also hold a {' or a '.join(below)}",
            help_only("give a `key=` that reads the fields to order by"),
        )


def orders_with_objects(cx: FnCtxt, t: Type, e: ast.expr) -> bool:
    return orders_objects(cx, t) and plain_class(cx, t, e, "eq") is None


def sort_order(cx: FnCtxt, e: ast.Call, items: Type, what: str, operands: list[ast.expr]) -> None:
    reject_mixed_order(cx, e, items, what)
    by_user = isinstance(items, ListT) and (orders_by_user(cx, items.elem) or orders_with_objects(cx, items.elem, e))
    if not isinstance(items, ListT) or not (ordered(items.elem) or by_user):
        raise error_at(
            e,
            Code.INVALID_ARGUMENT_TYPE,
            f"`{what}` orders items that are {ORDER_KINDS}, and objects of a class with `__lt__`; got {show(items)}",
            by_first(cx, e, items) if what == "sorted" else None,
        )
    cx.arguments[e] = [*operands, sort_keywords(cx, e, what)]


def sort_keywords(cx: FnCtxt, e: ast.Call, what: str) -> ast.expr:
    allowed = ("key", "reverse") if what in ("sort", "sorted") else ("key",)
    reverse: ast.expr = placed(ast.Constant(False), e)
    for kw in e.keywords:
        if kw.arg not in allowed:
            names = " and ".join(f"`{a}`" for a in allowed)
            raise error_at(
                kw.value,
                Code.INVALID_ARGUMENTS,
                f"`{what}` takes only the {names} keyword{'s' * (len(allowed) > 1)}",
            )
        if kw.arg == "reverse":
            reverse = kw.value
        elif e not in cx.keyed:
            raise error_at(kw.value, Code.INVALID_ARGUMENT_TYPE, NOT_A_KEY)
    t = cx.enter.expr(cx, reverse, BOOL, Mode.READ)
    if t != BOOL:
        raise error_at(reverse, Code.INVALID_ARGUMENT_TYPE, f"`reverse` must be a bool, got {show(t)}")
    return reverse


def key_order(cx: FnCtxt, e: ast.Call, key: Type, moving: str | None) -> None:
    reject_mixed_order(cx, e, ListT(key), "key")
    keys = cx.keyed[e].keys
    if ordered(key):
        return
    if key == JSONV or not (orders_by_user(cx, key) or orders_with_objects(cx, key, keys)):
        raise error_at(
            keys,
            Code.INVALID_ARGUMENT_TYPE,
            f"a key must give {ORDER_KINDS}, or an object of a class with `__lt__`; got {show(key)}",
            key_help(cx, keys, key),
        )
    target = keys.generators[0].target
    if moving is not None and isinstance(target, ast.Name) and named(access_path(keys.elt)[0], (target.id,)):
        raise error_at(
            keys,
            Code.BORROW_CONFLICT,
            f"the key gives a part of each item, the {show(key)}, while `{moving}` moves the items",
            help_only("let the key give the numbers or texts that the order compares"),
        )


def keyed_call(cx: FnCtxt, e: ast.Call, name: str) -> Type:
    keyed = cx.keyed[e]
    reverse = sort_keywords(cx, e, name)
    hidden = hidden_list(cx, e, name, keyed.hidden)
    keys = cx.enter.expr(cx, keyed.keys, None, Mode.READ)
    assert isinstance(keys, ListT)
    moved = hidden is not None and e not in cx.lent_items
    key_order(cx, e, keys.elem, name if moved or name == "sort" else None)
    if isinstance(e.func, ast.Attribute):
        return sort_by(cx, e, e.func.value, [keyed.keys, e.func.value, reverse])
    if hidden is None:
        return keyed_index(cx, e, name, keyed.keys)
    items = cx.types[hidden]
    assert isinstance(items, ListT)
    cx.calls[e] = KEYED_TARGETS[name]
    cx.arguments[e] = [keyed.keys, hidden, reverse][: 3 if name == "sorted" else 2]
    return items if name == "sorted" else items.elem


def hidden_list(cx: FnCtxt, e: ast.Call, name: str, hidden: tuple[str, ast.expr] | None) -> ast.Name | None:
    if hidden is None:
        return None
    local, source = hidden
    copying = name == "sorted" and is_variable_place(cx, source)
    lending = name == "sorted" and e in cx.viewable
    if lending and (isinstance(source, ast.ListComp | ast.BinOp) or starred(getattr(source, "elts", []))):
        cx.viewable.add(source)
    entries = entries_viewed(cx, source) if lending else None
    if entries is not None:
        cx.lent_items.add(e)
        source, listed = entries
        cx.keyed[e] = Keyed(cx.keyed[e].keys, (local, source))
        cx.define_local(local, listed, source_text(source), Kind.GATHER)
        read = loaded(local, source)
        cx.enter.expr(cx, read, None, Mode.OWN)
        return read
    cx.pinned.add(source)
    t = cx.enter.expr(cx, source, None, Mode.READ if copying else Mode.OWN)
    if not isinstance(t, ListT):
        source = lent_list(cx, source, t) if lending else placed(listed_over(cx, source, t, name), source)
        cx.keyed[e] = Keyed(cx.keyed[e].keys, (local, source))
        t, copying = cx.enter.expr(cx, source, None, Mode.OWN), False
    assert isinstance(t, ListT)
    kind = sorted_view(cx, e, source, t) if lending else Kind.LOCAL
    if copying and kind is Kind.LOCAL:
        source = read_as_lent(cx, source, t)
        cx.keyed[e] = Keyed(cx.keyed[e].keys, (local, source))
        copied_when_held(cx, e, source, t)
    cx.define_local(local, t, source_text(source), kind)
    listed = loaded(local, source)
    cx.enter.expr(cx, listed, None, Mode.OWN)
    return listed


def sorted_view(cx: FnCtxt, e: ast.Call, source: ast.expr, t: ListT) -> Kind:
    gathered = gathers_lent(cx, source)
    placed_items = is_variable_place(cx, source) and type(t) is ListT and lendable_type(t.elem)
    if holds_any(t) or not (gathered or (placed_items and shared_items(t))):
        return Kind.LOCAL
    cx.lent_items.add(e)
    return Kind.GATHER


def sort_by(cx: FnCtxt, e: ast.Call, receiver: ast.expr, arguments: list[ast.expr]) -> Type:
    require_list(receiver, "sort", cx.enter.expr(cx, receiver, None, Mode.INOUT))
    cx.calls[e] = Intrinsic.SORT_BY
    cx.arguments[e] = arguments
    return NONE


def keyed_index(cx: FnCtxt, e: ast.Call, name: str, keys: ast.ListComp) -> Type:
    source = keys.generators[0].iter
    if not loopable(cx, cx.types[source]):
        require_list(source, name, cx.types[source])
    cx.calls[e] = KEYED_INDEXES[name]
    cx.arguments[e] = [keys]
    return INT


def require_list(source: ast.expr, name: str, t: Type) -> ListT:
    if not isinstance(t, ListT):
        raise error_at(source, Code.INVALID_ARGUMENT_TYPE, f"`{name}` with a key takes a list, got {show(t)}")
    return t
