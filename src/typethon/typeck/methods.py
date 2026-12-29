import ast
from dataclasses import replace

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, CompileError, Fix, error_at, help_only, replaced
from typethon.middle.intrinsic import Intrinsic
from typethon.middle.program import SET_CHANGES, SET_MANY, SET_METHODS, SET_OPERATORS, SET_RESULTS, Gather
from typethon.middle.shared_copies import copied_items
from typethon.middle.types import (
    BOOL,
    BYTES,
    INT,
    INT_MAX,
    KEY_KINDS,
    NONE,
    STR,
    DictT,
    FrozenSetT,
    IterT,
    ListT,
    Mode,
    SetT,
    TupleT,
    Type,
    VarTupleT,
    fits,
    hashable,
    immutable,
    item_type,
    lendable_type,
    member_for,
    or_none,
    refinements,
    set_type,
    shared_items,
    show,
    wrapped_by,
)
from typethon.syntax.arguments import defaults_to_none
from typethon.syntax.astutil import placed, source_text
from typethon.syntax.calls import is_method
from typethon.syntax.comprehensions import gathered_first
from typethon.syntax.expressions import is_none, named
from typethon.syntax.new_nodes import as_list, called
from typethon.typeck.any_lending import read_as_lent
from typethon.typeck.arguments import (
    arity,
    no_keywords,
    read_again,
    read_argument,
    require_type,
    rewritten_call,
    typed_argument,
    typed_arguments,
)
from typethon.typeck.distinct import distinct_of, read_beside
from typethon.typeck.iteration import (
    DICT_VIEWS,
    iterated,
    kept_view,
    listed_argument,
    listed_over,
    loopable,
    looped_argument,
)
from typethon.typeck.joins import PLAIN, wider_items
from typethon.typeck.method_calls import receive
from typethon.typeck.number_methods import FLOAT_NAMES, INT_NAMES
from typethon.typeck.open_types import loosen
from typethon.typeck.places import callee_named, is_variable_place, lends, lends_default, settled, variable_place
from typethon.typeck.reductions import sort_order
from typethon.typeck.shown import has_equality
from typethon.typeck.state import FnCtxt
from typethon.typeck.text_methods import SPLITS, STR_OPTIONAL, STR_RANGED, STR_SIGNATURES
from typethon.typeck.typed_reads import set_first

KEYWORD_METHODS = ("sort", *SPLITS, "encode", "decode", "quantize", "splitlines", "to_bytes", "translate")
LIST_METHODS = {"append", "pop", "insert", "reverse", "sort", "clear", "extend", "index", "count", "remove"}
LIST_SEARCHES = {
    "index": (Intrinsic.LIST_INDEX, INT),
    "count": (Intrinsic.LIST_COUNT, INT),
    "remove": (Intrinsic.LIST_REMOVE, NONE),
}
TUPLE_METHODS = ("count", "index")
METHOD_OWNERS = {
    "list": LIST_METHODS,
    "str": {*STR_OPTIONAL, *STR_SIGNATURES, *STR_RANGED, *SPLITS, "join", "encode", "splitlines", "translate"},
    "int": INT_NAMES,
    "float": FLOAT_NAMES,
    "dict": {"get", "pop", "popitem", "clear", "update", "setdefault", "items", *DICT_VIEWS},
    "set": {"add", "discard", "remove", "pop", "clear", *SET_METHODS},
}
POURS = {
    (False, True): Intrinsic.EXTEND,
    (False, False): Intrinsic.ABSORB,
    (True, True): Intrinsic.UPDATE_PAIRS,
    (True, False): Intrinsic.ABSORB_PAIRS,
}
SET_CHANGING = {"add", "discard", "remove", "pop", "clear", *(i.value for i in SET_CHANGES)}
SET_UPDATES = {"add": Intrinsic.SET_ADD, "discard": Intrinsic.DISCARD, "remove": Intrinsic.SET_REMOVE}
ADDING = {*SET_OPERATORS[ast.BitOr], *SET_OPERATORS[ast.BitXor]}
GROWING = ADDING & SET_CHANGES
STOPPING: dict[Intrinsic, tuple[type[ast.cmpop], str]] = {
    Intrinsic.ISSUPERSET: (ast.In, "in"),
    Intrinsic.ISDISJOINT: (ast.NotIn, "not in"),
}


def pair_iterator(e: ast.expr) -> bool:
    return isinstance(e, ast.GeneratorExp) or (
        isinstance(e, ast.Call) and (named(e.func, ("zip", "enumerate")) or is_method(e, "items"))
    )


def iterator_update(cx: FnCtxt, arg: ast.expr, name: str) -> CompileError:
    written = f"dict({source_text(arg)})"
    message = f"`{name}` takes a dict or a list of pairs; an iterator would add its entries one by one as it runs"
    if isinstance(arg, ast.GeneratorExp):
        around = gathered_first(arg, cx.errors.text_at(arg), "dict(", "write `dict(...)` around it")
        return error_at(arg, Code.INVALID_ARGUMENT_TYPE, message, around)
    fix = Fix(f"write `{written}`", Applicability.UNSAFE, (replaced(arg, written),))
    return error_at(arg, Code.INVALID_ARGUMENT_TYPE, message, fix)


def appended(cx: FnCtxt, e: ast.Call, listed: ast.expr, elem: Type) -> Type:
    given = cx.arguments.get(e, e.args)
    arity(e, given, 1, "`append`")
    alone = is_none(given[0]) and elem in PLAIN
    got = NONE if alone else read_argument(cx, given, 0, (elem, Mode.OWN))
    fix = None if got == elem else wider_items(cx, listed, elem, got)
    if fix is not None:
        message = f"argument 1 of `append` must be {show(elem)}, got {show(got)}"
        raise error_at(given[0], Code.INVALID_ARGUMENT_TYPE, message, fix)
    if alone:
        got = read_argument(cx, given, 0, (elem, Mode.OWN))
    require_type(cx, given[0], got, elem, (0, "`append`"))
    return NONE


def list_method(cx: FnCtxt, e: ast.Call, f: ast.Attribute, name: str, recv: ListT) -> Type:
    receive(cx, f.value, recv, Mode.READ if name in ("index", "count") else Mode.INOUT)
    if name in LIST_SEARCHES:
        return list_search(cx, e, recv, name)
    if name == "extend":
        return poured(cx, e, recv, name)
    if name == "append":
        return appended(cx, e, f.value, recv.elem)
    if name == "insert":
        typed_arguments(cx, e, [(INT, Mode.READ), (recv.elem, Mode.OWN)], "`insert`")
        return NONE
    if name in ("reverse", "sort", "clear"):
        cx.arguments.pop(e, None)
        typed_arguments(cx, e, [], f"`{name}`")
        if name == "sort":
            sort_order(cx, e, recv, "sort", [])
        return NONE
    if e.args:
        typed_arguments(cx, e, [(INT, Mode.READ)], "`pop`")
        cx.calls[e] = Intrinsic.POP_AT
    else:
        typed_arguments(cx, e, [], "`pop`")
    return recv.elem


def poured(cx: FnCtxt, e: ast.Call, recv: ListT | DictT, name: str) -> Type:
    arity(e, e.args, 1, f"`{name}`")
    if isinstance(recv, ListT):
        extension_source(cx, e, name)
    if is_variable_place(cx, e.args[0]):
        e.args[0] = read_as_lent(cx, e.args[0], variable_place(cx, e.args[0]))
    lent = not shared_items(recv) or is_variable_place(cx, e.args[0])
    mode = Mode.READ if lent else Mode.OWN
    paired = False
    if isinstance(recv, DictT):
        paired = pairs_argument(cx, e, recv, name, mode)
    else:
        typed_arguments(cx, e, [(recv, mode)], f"`{name}`")
    if lent:
        copied_items(recv, e, f"`{name}`")
    cx.calls[e] = POURS[paired, lent]
    return NONE


def extension_source(cx: FnCtxt, e: ast.Call, name: str) -> None:
    arg = e.args[0]
    made = callee_named(cx, arg.func) if isinstance(arg, ast.Call) else None
    if made is not None and made.generator:
        e.args[0] = listed_over(cx, arg, iterated(cx, arg), name)
    if not is_variable_place(cx, arg):
        return
    held = variable_place(cx, arg)
    if held is not None and type(held) is not ListT and loopable(cx, held):
        e.args[0] = listed_over(cx, arg, held, name)


def pairs_argument(cx: FnCtxt, e: ast.Call, recv: DictT, name: str, mode: Mode) -> bool:
    arg = e.args[0]
    if pair_iterator(arg):
        raise iterator_update(cx, arg, name)
    pairs = ListT(TupleT((recv.key, recv.value)))
    given = cx.enter.expr(cx, arg, pairs if isinstance(arg, ast.List | ast.ListComp) else recv, mode)
    if given not in (recv, pairs):
        raise error_at(
            arg,
            Code.INVALID_ARGUMENT_TYPE,
            f"argument 1 of `{name}` must be {show(recv)} or {show(pairs)}, got {show(given)}",
        )
    return given == pairs


def keyword_entries(cx: FnCtxt, e: ast.Call, recv: DictT) -> None:
    if not e.keywords:
        return
    if recv.key != STR or any(kw.arg is None for kw in e.keywords) or len(e.args) > 1:
        raise error_at(
            e,
            Code.INVALID_ARGUMENTS,
            f"`update` takes keyword arguments for a dict with `str` keys, after at most one positional argument; "
            f"got {show(recv)}",
        )
    names: list[ast.expr | None] = [placed(ast.Constant(kw.arg), kw) for kw in e.keywords]
    values = [kw.value for kw in e.keywords]
    listed = e.args and (isinstance(e.args[0], ast.List) or isinstance(variable_place(cx, e.args[0]), ListT))
    if listed:
        pairs: list[ast.expr] = [
            placed(ast.Tuple([placed(ast.Constant(kw.arg), kw), kw.value], ast.Load()), kw.value) for kw in e.keywords
        ]
        e.args = [placed(ast.BinOp(e.args[0], ast.Add(), placed(ast.List(pairs, ast.Load()), e)), e)]
    else:
        entries = placed(ast.Dict(names, values), e)
        e.args = [placed(ast.BinOp(e.args[0], ast.BitOr(), entries), e) if e.args else entries]
    e.keywords = []


def list_search(cx: FnCtxt, e: ast.Call, recv: ListT, name: str) -> Type:
    if not hashable(recv.elem) and not has_equality(cx, recv.elem, e):
        raise error_at(
            e,
            Code.INVALID_ARGUMENT_TYPE,
            f"`{name}` looks for items that are {KEY_KINDS}, as `in` does; got {show(recv)}",
            help_only("an object is found by `==` only when its class defines `__eq__`"),
        )
    if name == "index" and len(e.args) > 1:
        return ranged_index(cx, e, recv)
    typed_arguments(cx, e, [(recv.elem, Mode.READ)], f"`{name}`")
    cx.calls[e], ret = LIST_SEARCHES[name]
    return ret


def ranged_index(cx: FnCtxt, e: ast.Call, recv: ListT) -> Type:
    if len(e.args) > 3:
        raise error_at(e, Code.INVALID_ARGUMENTS, f"`index` takes 1 to 3 arguments, got {len(e.args)}")
    stop = e.args[2] if len(e.args) == 3 else placed(ast.Constant(INT_MAX), e)
    cx.arguments[e] = [e.args[0], e.args[1], stop]
    typed_arguments(cx, e, [(recv.elem, Mode.READ), (INT, Mode.READ), (INT, Mode.READ)], "`index`")
    cx.calls[e] = Intrinsic.LIST_INDEX_IN
    return INT


def updated(cx: FnCtxt, e: ast.Call, f: ast.Attribute, recv: DictT) -> Type:
    try:
        keyword_entries(cx, e, recv)
        return poured(cx, e, recv, "update")
    except CompileError:
        shown = cx.displays.get(cx.bindings.key(f.value)) if isinstance(f.value, ast.Name) else None
        if shown is not None:
            loosen(cx, shown)
        raise


def dict_method(cx: FnCtxt, e: ast.Call, f: ast.Attribute, name: str, recv: DictT) -> Type:
    if name in DICT_VIEWS or name == "items":
        raise kept_view([e])
    if name == "setdefault":
        arity(e, e.args, 2, "`setdefault`")
    receive(cx, f.value, recv, Mode.READ if name == "get" else Mode.INOUT)
    if name == "update":
        return updated(cx, e, f, recv)
    if name == "clear" or name == "popitem":
        typed_arguments(cx, e, [], f"`{name}`")
        cx.calls[e] = Intrinsic(name)
        return NONE if name == "clear" else TupleT((recv.key, recv.value))
    if name == "pop":
        return dict_pop(cx, e, f, recv)
    if not immutable(recv.value) and len(e.args) != 1:
        return get_with_default(cx, e, f, recv)
    if not immutable(recv.value):
        cx.lookups.add(e)
    if len(e.args) == 1:
        dict_args(cx, e, recv, 1, "`get`")
        cx.calls[e] = Intrinsic.DICT_GET
        return or_none(recv.value)
    dict_args(cx, e, recv, 2, "`get`")
    return recv.value


def get_with_default(cx: FnCtxt, e: ast.Call, f: ast.Attribute, recv: DictT) -> Type:
    if not lendable_type(recv.value):
        raise error_at(
            f,
            Code.INVALID_CALL,
            f"`get` with a default of {show(recv)} cannot tell a stored `None` from the default",
            help_only("use `k in d` and `d[k]`"),
        )
    held = len(e.args) == 2 and any(lent(cx, e.args[1]) for lent in (is_variable_place, lends, lends_default))
    typed_arguments(cx, e, [(recv.key, Mode.READ), (recv.value, Mode.READ if held else Mode.OWN)], "`get`")
    rewritten = held and isinstance(e.args[1], ast.Call) and e.args[1] in cx.rewrites
    if rewritten or (held and (e.args[1] in cx.json_calls or e.args[1] in cx.wraps)):
        cx.uses[e.args[1]] = Mode.OWN
    elif held and cx.views.pop(e.args[1], None) is not None:
        typed_argument(cx, e.args[1], (recv.value, Mode.OWN), 1, "`get`")
    cx.lookups.add(e)
    cx.calls[e] = Intrinsic.DICT_GET
    return recv.value


def dict_pop(cx: FnCtxt, e: ast.Call, f: ast.Attribute, recv: DictT) -> Type:
    if defaults_to_none(e):
        cx.arguments[e] = e.args[:1]
        dict_args(cx, e, recv, 1, "`pop`")
        cx.calls[e] = Intrinsic.DICT_POP_OPT
        return or_none(recv.value)
    given = len(e.args) == 2
    dict_args(cx, e, recv, 1 + given, "`pop`")
    cx.calls[e] = Intrinsic.DICT_POP_OR if given else Intrinsic.DICT_POP
    return recv.value


def dict_args(cx: FnCtxt, e: ast.Call, recv: DictT, count: int, what: str) -> None:
    expected: list[tuple[Type | None, Mode]] = [(recv.key, Mode.READ), (recv.value, Mode.OWN)]
    typed_arguments(cx, e, expected[:count], what)


def set_method(cx: FnCtxt, e: ast.Call, f: ast.Attribute, name: str, recv: SetT) -> Type:
    if isinstance(recv, FrozenSetT) and name in SET_CHANGING:
        raise error_at(
            f,
            Code.UNRESOLVED_ATTRIBUTE,
            f"a frozenset has no method `{name}`, as it cannot be changed",
            help_only(f"annotate set[{show(recv.elem)}] to change it in place, or build a new frozenset"),
        )
    if name in SET_METHODS:
        return set_operation(cx, e, f, SET_METHODS[name], recv)
    receive(cx, f.value, recv, Mode.INOUT)
    if name in SET_UPDATES:
        typed_arguments(cx, e, [(recv.elem, Mode.OWN if name == "add" else Mode.READ)], f"`{name}`")
        cx.calls[e] = SET_UPDATES[name]
        return NONE
    typed_arguments(cx, e, [], f"`{name}`")
    return recv.elem if name == "pop" else NONE


def set_of(cx: FnCtxt, e: ast.Call) -> Type:
    return collected_set(cx, e, SetT, "set")


def key_set(cx: FnCtxt, e: ast.Call) -> Type:
    made = set_of(cx, e)
    if cx.calls[e] is Intrinsic.SET_OF and isinstance(cx.types.get(e.args[0]), DictT):
        cx.calls[e] = Intrinsic.KEY_SET
    return made


def frozenset_of(cx: FnCtxt, e: ast.Call) -> Type:
    return collected_set(cx, e, FrozenSetT, "frozenset")


def wanted_item(cx: FnCtxt, e: ast.Call, kind: str) -> Type | None:
    wanted = member_for(kind, cx.hints.get(e))
    return wanted.elem if isinstance(wanted, ListT | SetT) else None


def set_items(cx: FnCtxt, arg: ast.expr, wanted: Type | None) -> Type:
    cx.pinned.add(arg)
    if isinstance(arg, ast.GeneratorExp):
        cx.generators[arg] = Gather.SET
        return cx.enter.expr(cx, arg, None if wanted is None else SetT(wanted), Mode.OWN)
    hint = ListT(wanted) if wanted is not None and isinstance(arg, ast.List | ast.ListComp) else None
    if wanted is not None and refinements(wanted) and isinstance(arg, ast.Set | ast.SetComp):
        return cx.enter.expr(cx, arg, SetT(wanted), Mode.READ)
    return cx.enter.expr(cx, arg, hint, Mode.READ)


def collected_set(cx: FnCtxt, e: ast.Call, kind: type[SetT], name: str) -> Type:
    no_keywords(e)
    if len(e.args) != 1:
        raise error_at(e, Code.INVALID_ARGUMENTS, f"`{name}` takes one list, set or str, got {len(e.args)} arguments")
    if isinstance(e.args[0], ast.Tuple) and e.args[0].elts:
        e.args[0] = as_list(e.args[0])
    wanted = wanted_item(cx, e, name)
    t = set_items(cx, e.args[0], wanted)
    elem = item_type(t)
    cx.calls[e] = Intrinsic.SET_OF
    if elem is None or t == BYTES or wrapped_by(elem, wanted):
        looped = set_items(cx, looped_argument(cx, e, t, Gather.SET), wanted)
        assert isinstance(looped, SetT)
        return kind(looped.elem)
    if isinstance(t, FrozenSetT) and kind is FrozenSetT:
        cx.calls[e] = Intrinsic.COPY
    return kind(set_type(elem, e, set_first(cx, e.args[0], elem)).elem)


def first_owned(cx: FnCtxt, e: ast.Call) -> Type:
    return cx.enter.expr(cx, e.args[0], None, Mode.OWN)


def tuple_of(cx: FnCtxt, e: ast.Call) -> Type:
    no_keywords(e)
    if len(e.args) != 1:
        raise error_at(e, Code.INVALID_ARGUMENTS, f"`tuple` takes one iterable, got {len(e.args)} arguments")
    wanted = wanted_item(cx, e, "tuple")
    t = cx.enter.expr(cx, e.args[0], None if wanted is None else ListT(wanted), Mode.OWN)
    assert isinstance(t, ListT)
    cx.calls[e] = Intrinsic.TUPLE_OF
    return VarTupleT(t.elem)


def reads_on(a: ast.expr, op: Intrinsic) -> CompileError:
    word = STOPPING[op][1]
    return error_at(
        a,
        Code.INVALID_ARGUMENT_TYPE,
        f"`{op.value}` stops at the first item that settles the answer, and `{source_text(a)}` runs code for each item",
        help_only(f"write `all(x {word} s for x in xs)` with the set in a variable, which stops at the same item"),
    )


def stopping_search(cx: FnCtxt, e: ast.Call, f: ast.Attribute, op: Intrinsic) -> Type | None:
    items = e.args[0] if op in STOPPING else None
    if not isinstance(items, ast.GeneratorExp):
        return None
    if len(items.generators) != 1 or not settled(cx, f.value):
        raise reads_on(items, op)
    found = placed(ast.Compare(items.elt, [STOPPING[op][0]()], [read_again(cx, f.value)]), items.elt)
    return rewritten_call(cx, e, called("all", [placed(ast.GeneratorExp(found, items.generators), items)], e))


def held_beside(cx: FnCtxt, op: Intrinsic, given: Type, held: Type) -> bool:
    apart = any(distinct_of(cx, part) is not None for t in (given, held) for part in refinements(t))
    return fits(given, held) or (op not in GROWING and fits(held, given) and not apart)


def united(op: Intrinsic, held: SetT, given: Type) -> SetT:
    elem = item_type(given)
    kept = op not in ADDING or op in GROWING or elem is None or elem != held.elem or fits(elem, held.elem)
    return held if kept else replace(held, elem=elem)


def set_operand(cx: FnCtxt, a: ast.expr, op: Intrinsic, recv: SetT) -> ast.expr:
    listed = ListT(recv.elem)
    hint = recv if isinstance(a, ast.Call) else listed if isinstance(a, ast.List | ast.ListComp) else None
    cx.pinned.add(a)
    if op not in GROWING:
        read_beside(cx, recv, a)
    t = cx.enter.expr(cx, a, hint, Mode.READ)
    given = item_type(t) or t
    if op in ADDING and isinstance(t, ListT | SetT | DictT) and not held_beside(cx, op, given, recv.elem):
        cx.hinted.discard(a)
        want = DictT(recv.elem, t.value) if isinstance(t, DictT) else replace(t, elem=recv.elem)
        t = cx.enter.expr(cx, a, want, Mode.READ)
    if t == listed or (isinstance(t, SetT | DictT) and given == recv.elem):
        return a
    if op in STOPPING and isinstance(t, IterT):
        raise reads_on(a, op)
    if loopable(cx, t):
        strict = op in ADDING and given == recv.elem and not held_beside(cx, op, given, recv.elem)
        wraps = strict or wrapped_by(given, recv.elem)
        made = listed_over(cx, a, t, op.value)
        if cx.enter.expr(cx, made, listed if wraps else None, Mode.READ) == listed:
            return made
    raise error_at(
        a,
        Code.INVALID_ARGUMENT_TYPE,
        f"`{op.value}` of a {show(recv)} takes a set, a list or another iterable of {show(recv.elem)}, got {show(t)}",
    )


def set_operation(cx: FnCtxt, e: ast.Call, f: ast.Attribute, op: Intrinsic, recv: SetT) -> Type:
    receive(cx, f.value, recv, Mode.INOUT if op in SET_CHANGES else Mode.READ)
    no_keywords(e)
    if op in SET_MANY and not e.args:
        raise error_at(e, Code.INVALID_ARGUMENTS, f"`{op.value}` takes at least one set or list, got 0 arguments")
    if op not in SET_MANY and len(e.args) != 1:
        raise error_at(e, Code.INVALID_ARGUMENTS, f"`{op.value}` takes one set or list, got {len(e.args)} arguments")
    searched = stopping_search(cx, e, f, op)
    if searched is not None:
        return searched
    held = recv
    given: list[ast.expr] = []
    for a in e.args:
        given.append(set_operand(cx, listed_argument(cx, a, op.value), op, held))
        held = united(op, held, cx.types[given[-1]])
    e.args = given
    cx.calls[e] = op
    return BOOL if op in SET_RESULTS else NONE if op in SET_CHANGES else held
