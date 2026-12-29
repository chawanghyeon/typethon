import ast
from collections.abc import Sequence

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, CompileError, Fix, error_at, help_only, replaced
from typethon.lowering.iterables import items_of, loop_only
from typethon.middle.intrinsic import Intrinsic
from typethon.middle.program import DictView, FnDef, Func, Gather, LoopKind, Rewrite, Taken, Taking, taken_from
from typethon.middle.special import ITEMS
from typethon.middle.types import (
    INT,
    NONE,
    TEXTS,
    AsyncIterT,
    DictT,
    DynT,
    IterT,
    Kind,
    ListT,
    Mode,
    OptT,
    SetT,
    TupleT,
    Type,
    immutable,
    item_type,
    members_of,
    or_none,
    plain,
    present,
    repeated_item,
    show,
)
from typethon.syntax.astutil import placed, source_text, stands_for, write_as
from typethon.syntax.calls import calls_builtin, method_call
from typethon.syntax.comprehensions import items_written
from typethon.syntax.new_nodes import as_list, called, called_method, is_present, loaded, part_of, store_name
from typethon.syntax.walk import copied
from typethon.typeck.annotations import given_none, union_type
from typethon.typeck.library_objects import held_by_library, held_items
from typethon.typeck.lineage import method_named
from typethon.typeck.method_calls import base_type, operator_call, user_method
from typethon.typeck.none_asserts import held_help
from typethon.typeck.open_objects import refuse_open_loop
from typethon.typeck.places import reads_of, variable_place
from typethon.typeck.state import FnCtxt
from typethon.typeck.tables import as_table

DICT_VIEWS = {"keys": DictView.KEYS, "values": DictView.VALS}


def looped_argument(cx: FnCtxt, e: ast.Call, t: Type, mode: Gather) -> ast.GeneratorExp:
    name, loop = comprehension_over(
        cx, e.args[0], t, f"`{source_text(e.func)}`", taken_from(e, e.args[0], Taking.READS)
    )
    generator = placed(ast.GeneratorExp(name, [loop]), e.args[0])
    e.args[0] = generator
    cx.generators[generator] = mode
    return generator


def loopable(cx: FnCtxt, t: Type) -> bool:
    held = item_type(t) is not None or repeated_item(t) is not None or type(t) is IterT
    return held or method_named(cx, t, "__iter__") is not None


def reading_use(source: ast.expr, t: Type) -> Mode:
    if not isinstance(t, IterT):
        return Mode.READ
    return Mode.INOUT if isinstance(source, ast.Name) else Mode.OWN


def in_a_list(source: ast.expr, t: Type) -> Fix:
    text = f"list({source_text(source)})"
    how = Applicability.SAFE if isinstance(t, DictT | SetT) else Applicability.UNSAFE
    return Fix(f"write `{text}`, whose items are unpacked", how, (replaced(source, text),))


def unlisted(e: ast.Call, message: str) -> CompileError:
    text = f"list({source_text(e)})"
    advice = Fix(f"write `{text}` to hold the items in a list", Applicability.UNSAFE, (replaced(e, text),))
    return error_at(e, Code.INVALID_CALL, message, advice)


def comprehension_over(
    cx: FnCtxt, source: ast.expr, t: Type, what: str, by: Taken
) -> tuple[ast.Name, ast.comprehension]:
    if not isinstance(t, IterT) and not loopable(cx, t):
        raise error_at(
            source,
            Code.INVALID_ARGUMENT_TYPE,
            f"{what} takes a list, a set, a dict, a str, a `tuple[T, ...]` or a generator, got {show(t)}",
            unlooped(cx, source, t),
        )
    cx.prechecked.add(source)
    cx.uses[source] = reading_use(source, t)
    name = f"$i{cx.fresh()}"
    cx.taken[name] = by
    return loaded(name, source), ast.comprehension(store_name(name, source), source, [], 0)


def listed_over(cx: FnCtxt, source: ast.expr, t: Type, name: str) -> ast.ListComp:
    how = Taking.LISTS if name == "sorted" else Taking.HANDS_OUT
    item, loop = comprehension_over(cx, source, t, f"`{name}`", Taken(source, name, source_text(source), how))
    return placed(ast.ListComp(item, [loop]), source)


def listed_argument(cx: FnCtxt, source: ast.expr, name: str) -> ast.expr:
    if isinstance(source, ast.Tuple) and source.elts:
        return as_list(source)
    if loop_only(source) or walked(cx, source, variable_place(cx, source)) is not None:
        by = Taken(source, name, source_text(source), Taking.HANDS_OUT)
        return items_of(source, cx.fresh, cx.taken, by)
    return items_written(source)


def items_listed(cx: FnCtxt, it: ast.expr, t: TupleT) -> ast.List:
    reads = reads_of(cx, it, len(t.elems))
    items = [ast.Subscript(read, placed(ast.Constant(k), it), ast.Load()) for k, read in enumerate(reads)]
    return placed(ast.List([placed(item, it) for item in items], ast.Load()), it)


def counted_over(cx: FnCtxt, it: ast.expr) -> tuple[Kind, Type, LoopKind, DictView | None] | None:
    if isinstance(it, ast.Name) and it.id in cx.enums:
        return Kind.LOCAL, cx.enums[it.id].type(), LoopKind.MEMBERS, None
    if not calls_builtin(it, "range"):
        return None
    if not 1 <= len(it.args) <= 3 or it.keywords:
        raise error_at(it, Code.INVALID_ARGUMENTS, "range takes one to three int arguments")
    for a in it.args:
        if cx.enter.expr(cx, a, INT, Mode.READ) != INT:
            raise error_at(a, Code.INVALID_ARGUMENT_TYPE, "range arguments must be int")
    return Kind.LOCAL, INT, LoopKind.RANGE, None


def walked(cx: FnCtxt, it: ast.expr, t: Type | None) -> ast.Call | None:
    walker = cx.libraries.walked_by.get(t.name) if isinstance(t, DynT) else None
    return None if walker is None else called(walker, [it], it)


def any_item(cx: FnCtxt, it: ast.expr, t: TupleT) -> Type | None:
    item = repeated_item(t)
    if item is not None or not t.elems or not all(map(immutable, t.elems)):
        return item
    held = [plain(m) for part in t.elems for m in members_of(present(part) or part) if m != NONE]
    try:
        return union_type(cx, it, list(dict.fromkeys(held)), any(isinstance(part, OptT) for part in t.elems))
    except CompileError:
        return None


def iterated_object(cx: FnCtxt, it: ast.expr) -> Type:
    vars(it).pop("iterated_by", None)
    held = held_items(cx, it)
    if held is not it:
        vars(it)["iterated_by"] = held
        return iterated(cx, held)
    t = iterated(cx, it)
    if isinstance(t, TupleT) and (item := any_item(cx, it, t)) is not None:
        listed = items_listed(cx, it, t)
        vars(it)["iterated_by"] = listed
        return cx.enter.expr(cx, listed, ListT(item), Mode.READ)
    steps = walked(cx, it, t)
    if steps is not None:
        vars(it)["iterated_by"] = steps
        return iterated(cx, steps)
    if method_named(cx, t, "__iter__") is None:
        return t
    call, made = operator_call(cx, it, "__iter__", [it], t)
    target = cx.calls[call]
    assert isinstance(target, FnDef)
    cx.enter.check_aside(cx, cx.funcs[target.name])
    if not isinstance(made, IterT):
        raise error_at(
            it,
            Code.INVALID_LOOP,
            f"`__iter__` of {show(t)} gives {show(made)}, and a loop needs an `Iterator[...]` from it",
        )
    vars(it)["iterated_by"] = call
    return made


def element_loop(
    cx: FnCtxt, it: ast.expr, t: Type, rest: Taken | None = None
) -> tuple[Kind, Type, LoopKind, DictView | None]:
    if isinstance(t, AsyncIterT):
        raise error_at(
            it,
            Code.INVALID_LOOP,
            "an async generator is looped over with `async for`",
            help_only("write `async for` in an `async def`"),
        )
    if isinstance(t, IterT):
        return Kind.LOCAL, t.item, LoopKind.ITERATOR, None
    if isinstance(t, DictT):
        return Kind.LOOP, t.key, LoopKind.VIEW, DictView.KEYS
    if t in TEXTS:
        return Kind.LOCAL, item_type(t) or t, LoopKind.STR, None
    if isinstance(t, ListT | SetT):
        return Kind.LOOP, t.elem, LoopKind.ELEMENTS, None
    if rest is not None:
        raise error_at(
            rest.at,
            Code.INVALID_ASSIGNMENT,
            f"`{rest.text}` takes the rest of a list, a `tuple[T, ...]` or a str, "
            f"and a {show(t)} has a type for each of its items",
            help_only("give each item a name of its own, or hold the items in a list"),
        )
    refuse_open_loop(it, t)
    raise error_at(
        it,
        Code.INVALID_LOOP,
        f"can only loop over a list, a set, a str, a bytes, range(...) or an iterator, got {show(t)}",
        unlooped(cx, it, t),
    )


def iterated(cx: FnCtxt, it: ast.expr) -> Type:
    if it in cx.prechecked:
        return cx.types[it]
    cx.pinned.add(it)
    t = cx.enter.expr(cx, it, None, Mode.READ)
    if isinstance(t, IterT):
        cx.uses[it] = reading_use(it, t)
    return t


def unlooped(cx: FnCtxt, it: ast.expr, t: Type) -> Fix | None:
    if method_named(cx, t, "__next__") is not None:
        return help_only(f"write `def __iter__(self) -> Self:` and `return self` in `{show(t)}`")
    if t == INT:
        text = f"range({source_text(it)})"
        if isinstance(it, ast.Constant) or calls_builtin(it, "len") or calls_builtin(it, "int"):
            return Fix(f"count up to it with `{text}`", Applicability.UNSAFE, (replaced(it, text),))
        return help_only(f"count up to it with `{text}`, or give it the list to loop over")
    loops = isinstance(t, OptT) and isinstance(t.inner, ListT | SetT | DictT)
    return held_help(cx, it, t) if loops else as_table(cx, it, t)


def or_other(cx: FnCtxt, e: ast.Call, default: ast.Name, t: OptT) -> Type:
    found, source = f"$t{cx.fresh()}", cx.bindings.copied(e.args[0])
    step = called("next", [source, placed(ast.Constant(None), e)], e)
    first = placed(ast.NamedExpr(store_name(found, e), step), e)
    made = placed(ast.IfExp(is_present(first, e), loaded(found, e), cx.bindings.copied(default)), e)
    cx.rewrites[e] = Rewrite(made)
    return cx.enter.expr(cx, made, t, Mode.OWN)


def next_item(cx: FnCtxt, e: ast.Call) -> Type:
    if e.keywords or not 1 <= len(e.args) <= 2:
        raise error_at(e, Code.INVALID_ARGUMENTS, "`next` takes an iterator and an optional default")
    source = e.args[0]
    if isinstance(source, ast.GeneratorExp):
        cx.generators[source] = Gather.FIRST
        item = iterated(cx, source)
    else:
        t = iterated(cx, source)
        step = method_named(cx, t, "__next__")
        if step is not None and len(e.args) == 1:
            return stepped(cx, e, step, t)
        item = item_left(cx, e, t)
    cx.calls[e] = Intrinsic.NEXT
    if len(e.args) == 1:
        return item
    default = e.args[1]
    if given_none(cx, default):
        return or_none(item)
    if isinstance(default, ast.Name) and cx.enter.expr(cx, default, None, Mode.READ) == OptT(item):
        return or_other(cx, e, default, OptT(item))
    if cx.enter.expr(cx, default, item, Mode.OWN) != item:
        raise error_at(default, Code.INVALID_ARGUMENT_TYPE, f"the default of `next` must be {show(item)} or None")
    return item


def first_of(cx: FnCtxt, source: ast.expr) -> Type:
    if isinstance(source, ast.GeneratorExp):
        cx.generators[source] = Gather.FIRST
        return iterated(cx, source)
    return item_given(source, iterated(cx, source))


def item_given(source: ast.expr, t: Type) -> Type:
    if not isinstance(t, IterT) or isinstance(t, AsyncIterT):
        raise error_at(source, Code.INVALID_ARGUMENT_TYPE, f"`next` takes an iterator, got {show(t)}")
    return t.item


def throw_item(cx: FnCtxt, e: ast.Call) -> Type:
    source, caught = e.args
    if not isinstance(iterated(cx, source), IterT):
        raise error_at(source, Code.INVALID_ARGUMENT_TYPE, "a `with` resumes the generator it made")
    cx.enter.expr(cx, caught, None, Mode.READ)
    cx.calls[e] = Intrinsic.THROW
    return NONE


def ended_value(cx: FnCtxt, e: ast.Call, maybe: bool) -> Type:
    source = e.args[0] if maybe else cx.delegated
    if source is None:
        raise CompileError()
    t = iterated(cx, source) if maybe else cx.types.get(source)
    result = t.result if isinstance(t, IterT) else NONE
    if result == NONE:
        shown = "" if t is None else f", as `{source_text(source)}` is `{show(t)}`"
        raise error_at(
            e,
            Code.INVALID_GENERATOR,
            f"`{source_text(e)}` has no value{shown}",
            help_only("annotate the generator `Generator[T, None, R]` and end it with `return value`"),
        )
    cx.calls[e] = Intrinsic.RETURNED
    return or_none(result) if maybe else result


def kept_view(views: Sequence[ast.expr], holder: str = "list") -> CompileError:
    texts = [f"{holder}({source_text(view)})" for view in views]
    edits = tuple(map(replaced, views, texts))
    fix = Fix(f"make a {holder} of it: `{texts[0]}`", Applicability.UNSAFE, edits) if holder else None
    return error_at(views[0], Code.INVALID_CALL, "`keys()`, `values()` and `items()` can only be looped over", fix)


def dict_view(cx: FnCtxt, it: ast.expr) -> tuple[ast.Call, ast.Attribute] | None:
    view = method_call(it)
    if view is None or view[1].attr not in (*DICT_VIEWS, "items"):
        return None
    view[1].value = held_by_library(cx, view[1].value)
    return view if isinstance(base_type(cx, view[1].value), DictT) else None


def dict_view_loop(cx: FnCtxt, it: ast.Call, f: ast.Attribute) -> tuple[Kind, Type, LoopKind, DictView]:
    if it.args or it.keywords:
        raise error_at(it, Code.INVALID_ARGUMENTS, f"`{f.attr}` takes no arguments")
    t = cx.enter.expr(cx, f.value, None, Mode.READ)
    assert isinstance(t, DictT)
    return Kind.LOOP, t.key if f.attr == "keys" else t.value, LoopKind.VIEW, DICT_VIEWS[f.attr]


def stepped(cx: FnCtxt, e: ast.Call, step: Func, t: Type) -> Type:
    source = e.args[0]
    write_as(e, copied(stands_for(e)))
    f = part_of(source, "__next__", source)
    e.func, e.args = f, []
    cx.receivers.add(e)
    return user_method(cx, e, f, step, t)


def item_left(cx: FnCtxt, e: ast.Call, t: Type) -> Type:
    source = e.args[0]
    if method_named(cx, t, "__next__") is not None:
        if isinstance(t, DynT):
            raise error_at(
                e,
                Code.INVALID_GENERATOR,
                f"`next` with a default reads one class, and `{source_text(source)}` may be any subclass of {show(t)}",
                help_only("write `next(...)` without the default in a `try`, and catch `StopIteration`"),
            )
        e.args[0] = called_method(source, ITEMS, [], source)
        t = iterated(cx, e.args[0])
    lines = walked(cx, source, t)
    if lines is not None:
        e.args[0] = lines
        t = iterated(cx, lines)
    return item_given(source, t)
