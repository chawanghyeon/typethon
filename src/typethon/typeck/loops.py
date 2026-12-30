import ast
from dataclasses import dataclass, replace

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, Fix, error_at, help_only
from typethon.lowering.iterables import one_for_all
from typethon.middle.intrinsic import Intrinsic
from typethon.middle.program import DictView, ForLoop, LoopKind, Taken, Taking
from typethon.middle.shared_copies import shared_copy
from typethon.middle.special import BACKWARD
from typethon.middle.types import (
    INT,
    JSONV,
    NONE,
    AsyncIterT,
    DictT,
    IterT,
    Kind,
    ListT,
    Mode,
    OptT,
    SetT,
    Type,
    VarTupleT,
    fits,
    immutable,
    of_any_length,
    parts_of,
    sequenced,
    shares,
    show,
)
from typethon.syntax.astutil import placed, source_text, write_as
from typethon.syntax.calls import call_args, calls_builtin
from typethon.syntax.expressions import is_constant, is_place, listed_items, named
from typethon.syntax.new_nodes import called_method, loaded, part_of, store_name
from typethon.typeck.annotations import narrowed_fix
from typethon.typeck.any_paths import PARTS, any_rows
from typethon.typeck.blocks import after_loop, block, check_loop, poison
from typethon.typeck.displays import list_literal
from typethon.typeck.expressions import expr
from typethon.typeck.iteration import (
    DICT_VIEWS,
    counted_over,
    dict_view,
    dict_view_loop,
    element_loop,
    iterated_object,
    listed_over,
    unlisted,
)
from typethon.typeck.library_objects import held_by_library, looping_keys
from typethon.typeck.lineage import method_named
from typethon.typeck.method_calls import base_type
from typethon.typeck.narrowing import end_picked, iterator_of, kill_paths, untouched, verify_untouched
from typethon.typeck.never_returns import recover
from typethon.typeck.places import called_function
from typethon.typeck.renames import named_by_type
from typethon.typeck.state import FnCtxt, LoopExits
from typethon.typeck.turned_rows import turns_rows
from typethon.typeck.variables import declare, variable

GATHERED_INTO = {Taking.LISTS: ListT, Taking.DICTS: DictT, Taking.REST: ListT}
PART_KINDS = (LoopKind.ELEMENTS, LoopKind.VIEW, LoopKind.STR, LoopKind.RANGE, LoopKind.ITERATOR)
PARTS_TAKEN = "a list, a `tuple[T, ...]`, a set, a dict, a dict view, a str, `range(...)` or an iterator"


@dataclass(frozen=True)
class Unpacked:
    how: LoopKind
    kinds: list[Kind]
    elems: list[Type]
    parts: tuple[ForLoop, ...] = ()
    strict: bool = False
    view: DictView | None = None


def taken_items(by: Taken, item: Type) -> CompileError:
    if by.how in GATHERED_INTO:
        return shared_copy(GATHERED_INTO[by.how], item, by.at, f"`{by.text}`")
    return error_at(
        by.at,
        Code.SHARED_REFERENCE,
        f"`{by.text}` hands out the {show(item)} objects that `{by.source}` still holds in CPython; "
        f"loop over `{by.source}` and take `copy.deepcopy` of the item",
    )


def may_be_none(cx: FnCtxt, target: ast.expr) -> bool:
    var = variable(cx, target)[1] if isinstance(target, ast.Name) else None
    return var is not None and var.kind is not Kind.LOOP and (var.type == NONE or isinstance(var.type, OptT))


def assign_optionals(cx: FnCtxt, s: ast.For) -> None:
    parts = listed_items(s.target)
    for at, target in enumerate(parts):
        if not may_be_none(cx, target):
            continue
        name = f"$i{cx.fresh()}"
        parts[at] = store_name(name, target)
        write_as(parts[at], target)
        s.body.insert(0, placed(ast.Assign([target], loaded(name, target)), target))
    s.target = placed(ast.Tuple(parts, ast.Store()), s.target) if isinstance(s.target, ast.Tuple) else parts[0]


def gives_any(cx: FnCtxt, it: ast.expr) -> bool:
    if (
        PARTS not in cx.funcs
        or dict_view(cx, it) is not None
        or calls_builtin(it, "enumerate")
        or calls_builtin(it, "zip")
    ):
        return False
    if isinstance(it, ast.Call) and calls_builtin(it, "reversed") and len(it.args) == 1:
        return gives_any(cx, it.args[0])
    cx.pinned.add(it)
    t = iterated_object(cx, it)
    return isinstance(t, IterT) and not isinstance(t, AsyncIterT) and t.item == JSONV


def unpack_inside(cx: FnCtxt, s: ast.For, target: ast.Tuple) -> None:
    name = f"$i{cx.fresh()}"
    s.target = store_name(name, target)
    write_as(s.target, target)
    s.body.insert(0, placed(ast.Assign([target], loaded(name, target)), target))


def stmt_For(cx: FnCtxt, s: ast.For) -> None:
    try:
        heading(cx, s)
        keyed = True
    except CompileError as e:
        recover(cx, e)
        poison(cx, s.target)
        keyed = False
    end_picked(cx, s)
    picked = untouched(cx, s.body)
    if keyed:
        exits = keyed_loop(cx, s)
    else:
        exits = check_loop(cx, s.body)
    verify_untouched(cx, s.body, picked)
    cx.delegated = cx.for_loops[s].source if s in cx.for_loops else None
    after_loop(cx, s, block(cx, s.orelse), exits)


def heading(cx: FnCtxt, s: ast.For) -> None:
    assign_optionals(cx, s)
    if isinstance(s.target, ast.Tuple) and gives_any(cx, s.iter):
        unpack_inside(cx, s, s.target)
    if isinstance(s.target, ast.Tuple):
        tuple_loop(cx, s, s.target)
    elif isinstance(s.target, ast.Name):
        kind, elem = loop_element(cx, s)
        loop_var(cx, s.target, kind, elem)
    else:
        raise error_at(s.target, Code.INVALID_LOOP, "a for loop needs a loop variable or a tuple of them")


def loop_var(cx: FnCtxt, target: ast.expr, kind: Kind, elem: Type) -> None:
    if not isinstance(target, ast.Name):
        raise error_at(target, Code.INVALID_LOOP, "a loop unpacks into plain variables")
    kill_paths(cx, {cx.bindings.key(target)}, set())
    by = cx.taken.get(target.id)
    lent = target.id in cx.lenders
    if by is not None and by.how is Taking.EVERY_KEY and shares(elem):
        raise one_for_all(by.at)
    if by is not None and by.how is not Taking.READS and kind is Kind.LOOP and shares(elem) and not lent:
        raise taken_items(by, elem)
    func, var = variable(cx, target)
    kind = Kind.LOCAL if immutable(elem) else kind
    if var is None:
        declare(cx, func, target, kind, elem)
    elif var.kind != kind or var.type != elem or not fits(elem, var.type):
        known = f"`{target.id}` is already a {var.kind.value} of type {show(var.type)}"
        fix = named_by_type(cx, target, elem, help_only("give this loop another variable name"))
        raise error_at(target, Code.NAME_CONFLICT, f"{known}", fix)
    cx.types[target] = elem


def tuple_loop(cx: FnCtxt, s: ast.For, target: ast.Tuple) -> None:
    it, backward = loop_source(cx, s)
    unpacked = tuple_elements(cx, it, len(target.elts), rest_of(cx, target))
    record_loop(cx, s, ForLoop(unpacked.how, iterator_of(it), backward, unpacked.view, unpacked.parts, unpacked.strict))
    if len(unpacked.elems) != len(target.elts):
        raise error_at(
            target,
            Code.INVALID_LOOP,
            f"cannot unpack {len(unpacked.elems)} values into {len(target.elts)} names",
        )
    for name, kind, elem in zip(target.elts, unpacked.kinds, unpacked.elems, strict=True):
        loop_var(cx, name, kind, elem)


def keyed_loop(cx: FnCtxt, s: ast.For) -> LoopExits:
    keys = looping_keys(cx, s)
    cx.key_loops += [] if keys is None else [keys]
    exits = check_loop(cx, s.body)
    if keys is not None:
        cx.key_loops.pop()
    return exits


def rest_of(cx: FnCtxt, target: ast.Tuple) -> Taken | None:
    last = target.elts[-1]
    by = cx.taken.get(last.id) if isinstance(last, ast.Name) else None
    return by if by is not None and by.how is Taking.REST else None


def unpacked_keys(it: ast.expr, t: Type, names: int) -> Fix | None:
    if not isinstance(t, DictT) or sequenced(t.key) or names != 2:
        return None
    fix = narrowed_fix(it, "{}.items()")
    return replace(fix, message=f"loop over its keys and values: `{fix.edits[0].content}`")


def tuple_elements(cx: FnCtxt, it: ast.expr, names: int, rest: Taken | None) -> Unpacked:
    view = dict_view(cx, it)
    if view is not None and view[1].attr == "items":
        call, f = view
        t = expr(cx, f.value, None, Mode.READ)
        if call.args or call.keywords:
            raise error_at(call, Code.INVALID_ARGUMENTS, "`items()` takes no arguments")
        assert isinstance(t, DictT)
        return Unpacked(LoopKind.ITEMS, [Kind.LOOP, Kind.LOOP], [t.key, t.value])
    if view is not None:
        _, elem, _, shown = dict_view_loop(cx, *view)
        return viewed_rows(cx, it, elem, names, shown)
    if calls_builtin(it, "enumerate"):
        return enumerate_elements(cx, it, rest)
    if calls_builtin(it, "zip") and not turns_rows(it):
        return zip_elements(cx, it)
    return row_elements(cx, it, names, rest)


def row_elements(cx: FnCtxt, it: ast.expr, names: int, rest: Taken | None) -> Unpacked:
    cx.pinned.add(it)
    listed = any_rows(cx, it, names)
    if listed is not None:
        vars(it)["iterated_by"] = listed
        cx.pinned.add(listed)
    t = iterated_object(cx, it) if listed is None else expr(cx, listed, None, Mode.READ)
    if isinstance(t, IterT) and not isinstance(t, AsyncIterT) and (sequenced(t.item) or of_any_length(t.item)):
        parts = (t.item.elem,) * names if of_any_length(t.item) else parts_of(t.item)
        return Unpacked(LoopKind.ITERATOR, [Kind.LOCAL] * len(parts), list(parts))
    if isinstance(t, DictT) and sequenced(t.key):
        return rows_of(t.key, names, DictView.KEYS)
    if not isinstance(t, ListT | SetT) or not unpacks(t.elem, isinstance(t, ListT)):
        raise not_rows(it, t, unpacked_keys(it, t, names) if rest is None else None)
    return rows_of(t.elem, names)


def unpacks(row: Type, listed: bool) -> bool:
    return sequenced(row) or (listed and of_any_length(row))


def not_rows(it: ast.expr, t: Type, fix: Fix | None) -> CompileError:
    taken = "a list or set of tuples, a list of lists, `items()` or `enumerate(...)`"
    return error_at(it, Code.INVALID_LOOP, f"can only unpack {taken}, got {show(t)}", fix)


def rows_of(row: Type, names: int, view: DictView | None = None) -> Unpacked:
    held = [row.elem] * names if of_any_length(row) else list(parts_of(row))
    return Unpacked(LoopKind.ROWS, [Kind.LOOP] * len(held), held, view=view)


def viewed_rows(cx: FnCtxt, it: ast.expr, row: Type, names: int, view: DictView) -> Unpacked:
    if not unpacks(row, view is DictView.VALS):
        raise not_rows(it, ListT(row), None)
    return rows_of(row, names, view)


def enumerate_elements(cx: FnCtxt, it: ast.Call, rest: Taken | None) -> Unpacked:
    args = call_args(it)
    if not 1 <= len(args) <= 2 or len(it.args) < 1 or any(kw.arg != "start" for kw in it.keywords):
        raise error_at(it, Code.INVALID_ARGUMENTS, "`enumerate` takes an iterable and an optional int start")
    if calls_builtin(args[0], "zip") and not turns_rows(args[0]):
        inner = zip_elements(cx, args[0])
    else:
        part, kind, elem = loop_part(cx, args[0], "enumerate", rest)
        inner = Unpacked(LoopKind.ENUMERATE, [kind], [elem], (part,))
    if len(args) == 2 and expr(cx, args[1], INT, Mode.READ) != INT:
        raise error_at(args[1], Code.INVALID_ARGUMENT_TYPE, "the `enumerate` start must be an int")
    return replace(inner, how=LoopKind.ENUMERATE, kinds=[Kind.LOCAL, *inner.kinds], elems=[INT, *inner.elems])


def zip_elements(cx: FnCtxt, it: ast.Call) -> Unpacked:
    flags = [
        kw.value
        for kw in it.keywords
        if kw.arg == "strict" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, bool)
    ]
    if not it.args or len(flags) != len(it.keywords):
        raise error_at(it, Code.INVALID_ARGUMENTS, "`zip` takes iterables and an optional `strict=True` or `False`")
    found = [loop_part(cx, a, "zip") for a in it.args]
    parts = tuple(part for part, _, _ in found)
    strict = any(is_constant(f, True) for f in flags)
    return Unpacked(LoopKind.ZIP, [kind for _, kind, _ in found], [elem for _, _, elem in found], parts, strict)


def every_member(cx: FnCtxt, enum: ast.Name) -> ast.List:
    members = [part_of(loaded(enum.id, enum), name, enum) for name in cx.enums[enum.id].members]
    return placed(ast.List(list(members), ast.Load()), enum)


def loop_part(cx: FnCtxt, it: ast.expr, what: str, rest: Taken | None = None) -> tuple[ForLoop, Kind, Type]:
    view = dict_view(cx, it)
    if view is not None and view[1].attr == "items":
        raise error_at(it, Code.INVALID_ARGUMENT_TYPE, f"`{what}` does not take `items()`; loop over it directly")
    if isinstance(it, ast.Call) and named(it.func, ("zip", "enumerate")) and not turns_rows(it):
        raise unlisted(it, f"`{what}` reads the items of `{source_text(it)}` from a list")
    if calls_builtin(it, "reversed"):
        return reversed_part(cx, it)
    if isinstance(it, ast.Name) and it.id in cx.enums:
        vars(it)["iterated_by"] = members = every_member(cx, it)
        kind, elem, how, shown = loop_over(cx, members)
    else:
        kind, elem, how, shown = loop_over(cx, it, rest)
    if how not in PART_KINDS:
        raise error_at(it, Code.INVALID_ARGUMENT_TYPE, f"`{what}` takes {PARTS_TAKEN}")
    return ForLoop(how, part_source(cx, it, shown), False, shown), kind, elem


def part_source(cx: FnCtxt, it: ast.expr, shown: DictView | None) -> ast.expr:
    view = None if shown is None else dict_view(cx, it)
    return iterator_of(it) if view is None else view[1].value


def reversed_part(cx: FnCtxt, it: ast.Call) -> tuple[ForLoop, Kind, Type]:
    _, source, backward = reversed_source(cx, it)
    kind, elem, how, shown = loop_over(cx, source)
    loop = ForLoop(how, part_source(cx, source, shown), backward, shown)
    check_reversible(cx, it, source, loop)
    return loop, kind, elem


def loop_source(cx: FnCtxt, s: ast.For) -> tuple[ast.expr, bool]:
    if not calls_builtin(s.iter, "reversed"):
        return s.iter, False
    s.iter, source, backward = reversed_source(cx, s.iter)
    return source, backward


def reversed_source(cx: FnCtxt, it: ast.Call) -> tuple[ast.expr, ast.expr, bool]:
    if len(it.args) != 1 or it.keywords:
        raise error_at(it, Code.INVALID_ARGUMENTS, "`reversed` takes one list, dict, str or range(...)")
    source = it.args[0]
    if is_place(source) and base_type(cx, source) == JSONV:
        listed = listed_over(cx, source, JSONV, "reversed")
        return placed(ast.Call(it.func, [listed], []), it), listed, True
    if not is_place(source) or method_named(cx, base_type(cx, source), BACKWARD) is None:
        return it, source, True
    made = called_method(source, BACKWARD, [], it)
    return made, made, False


def loop_element(cx: FnCtxt, s: ast.For) -> tuple[Kind, Type]:
    it, backward = loop_source(cx, s)
    kind, elem, how, view = loop_over(cx, it)
    if how is LoopKind.ELEMENTS and view is None and not backward and shares(elem) and fresh_list(cx, it):
        kind, how = Kind.LOCAL, LoopKind.CONSUME
    record_loop(cx, s, ForLoop(how, iterator_of(it), backward, view))
    return kind, elem


def fresh_list(cx: FnCtxt, it: ast.expr) -> bool:
    if type(cx.types.get(it)) not in (ListT, VarTupleT):
        return False
    if it in cx.opened_reads or cx.calls.get(it) in (Intrinsic.DEEPCOPY, Intrinsic.SHALLOW_COPY):
        return True
    if isinstance(it, ast.List | ast.Tuple | ast.ListComp):
        return it not in cx.comprehensions or cx.comprehensions[it][0] not in cx.lent_gathers
    callee = called_function(cx, it)
    return callee is not None and not callee.lends


def reversible(cx: FnCtxt, it: ast.expr, loop: ForLoop) -> bool:
    if loop.view is None and loop.kind is not LoopKind.ITEMS:
        return loop.kind in (LoopKind.RANGE, LoopKind.STR) or isinstance(cx.types.get(loop.source), ListT)
    return iterator_of(it) is it or held_by_library(cx, it) is not it


def check_reversible(cx: FnCtxt, at: ast.expr, it: ast.expr, loop: ForLoop) -> None:
    if loop.backward and not reversible(cx, it, loop):
        raise error_at(at, Code.INVALID_ARGUMENTS, "`reversed` takes a list, a dict, a str or range(...)")


def record_loop(cx: FnCtxt, s: ast.For, loop: ForLoop) -> None:
    if isinstance(s.iter, ast.Call) and loop.backward:
        check_reversible(cx, s.iter, s.iter.args[0], loop)
    cx.for_loops[s] = loop


def loop_over(cx: FnCtxt, it: ast.expr, rest: Taken | None = None) -> tuple[Kind, Type, LoopKind, DictView | None]:
    counted = counted_over(cx, it)
    if counted is not None:
        return counted
    view = dict_view(cx, it)
    if view is not None and view[1].attr in DICT_VIEWS:
        return dict_view_loop(cx, *view)
    if isinstance(it, ast.Tuple):
        t = list_literal(cx, it, None)
        cx.types[it] = t
        cx.uses[it] = Mode.READ
        assert isinstance(t, ListT)
        return Kind.LOOP, t.elem, LoopKind.ELEMENTS, None
    return element_loop(cx, it, iterated_object(cx, it), rest)
