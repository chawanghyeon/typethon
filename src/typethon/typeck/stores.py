import ast
from collections import Counter
from functools import partial
from typing import cast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, CompileError, Fix, error_at, help_only
from typethon.lowering.unpacking import one_by_one
from typethon.middle.function_names import INIT, LOCALS, PART_LOCAL
from typethon.middle.library import Twins
from typethon.middle.program import Destructure, Func, Once, Rewrite, Steps, Var
from typethon.middle.special import BINARY, NOTED, SETTER, UPDATING
from typethon.middle.typed_keys import DEL, PUT, TypedDecl
from typethon.middle.types import (
    FLOAT,
    INT,
    JSONV,
    NONE,
    TEXTS,
    ClassT,
    DictT,
    DynT,
    Kind,
    ListT,
    Mode,
    OptT,
    TupleT,
    Type,
    UnionT,
    VarTupleT,
    fits,
    immutable,
    is_copy,
    lendable_type,
    misfit,
    of_any_length,
    parts_of,
    plain,
    present,
    required_type,
    sequenced,
    show,
    wrapped_by,
)
from typethon.syntax.astutil import placed, source_text, write_as
from typethon.syntax.branches import removed
from typethon.syntax.calls import empty_set, empty_table
from typethon.syntax.expressions import access_path, impure, is_none, is_place, same_expression
from typethon.syntax.names import plain_names, read_names
from typethon.syntax.new_nodes import called_method, loaded, store_name, tuple_of
from typethon.syntax.scopes import parameter_names
from typethon.syntax.statements import paired, unpack_iterator, unpacks_iterator
from typethon.syntax.walk import own_nodes, walk
from typethon.typeck.annotations import mismatch, unassignable, wrong_count
from typethon.typeck.any_paths import any_parts, item_change_within, path_within
from typethon.typeck.arguments import read_again
from typethon.typeck.assignments import (
    AS_GIVEN,
    assign_value,
    bind_local,
    changed_owner,
    check_writable,
    gives_another,
    immovable,
    is_among,
    learned_type,
    lendable_part,
    new_type_of,
    note_change,
    note_given,
    require_assignable,
    require_replaceable,
    require_same_target,
    same_kind,
    slice_target,
    starts_as_none,
    writable_place,
)
from typethon.typeck.conditions import ASSIGNED, each_leaf
from typethon.typeck.displays import stmt_Steps
from typethon.typeck.distinct import kept_apart, read_beside
from typethon.typeck.enum_calls import held_value
from typethon.typeck.expressions import expr
from typethon.typeck.iteration import in_a_list, listed_over, loopable
from typethon.typeck.library_objects import held_by_library
from typethon.typeck.lineage import getter_of, library_type, method_named, typed_decl
from typethon.typeck.method_calls import operator_call, sliced_call
from typethon.typeck.narrowing import MEMBERS, kill_paths, path_key
from typethon.typeck.none_asserts import held_help
from typethon.typeck.open_fields import learn_joined, learn_store
from typethon.typeck.open_types import partial_kind
from typethon.typeck.operators import binop_type, reflected_method
from typethon.typeck.places import (
    is_variable_place,
    key_of,
    lends,
    list_item,
    only_lends,
    owner_type,
    place_type,
    remember_optional,
    stored_type,
)
from typethon.typeck.renames import rebinding, turned_float
from typethon.typeck.state import FnCtxt, Narrowed
from typethon.typeck.turned_rows import named_columns
from typethon.typeck.typed_dict_calls import literal_key, removable, typed_field, writable
from typethon.typeck.variables import named_variable, variable, visible
from typethon.validate.syntax import index_names, stored_roots

DELETABLE = (Kind.LOCAL, Kind.READ, Kind.OWN, Kind.BORROW, Kind.VIEW)


def typed_augmented(cx: FnCtxt, target: ast.expr) -> None:
    base = owner_type(cx, target)
    decl = typed_decl(cx, base)
    if decl is not None and base is not None and isinstance(target, ast.Subscript):
        key = literal_key(target.slice, target, decl)
        writable(target, decl, key)
        typed_field(target, key)
        stored_type(cx, target, base)


def typed_store(cx: FnCtxt, target: ast.Subscript, base: Type, decl: TypedDecl, value: ast.expr) -> bool:
    key = literal_key(target.slice, target, decl)
    writable(target, decl, key)
    if not key.required:
        cx.reflected.add(set_through(cx, target, base, f"{PUT}{key.name}", [value]))
    return not key.required


def typed_delete(cx: FnCtxt, target: ast.Subscript, decl: TypedDecl) -> None:
    key = literal_key(target.slice, target, decl)
    removable(target, decl, key)
    set_through(cx, target, cx.libraries.object_type(decl.name), f"{DEL}{key.name}", [])


def is_field_path(e: ast.expr) -> bool:
    return isinstance(e, ast.Attribute) and all(isinstance(p, ast.Attribute | ast.Name) for p in access_path(e))


def held_apart(cx: FnCtxt, target: ast.Tuple, value: ast.expr, node: ast.AST) -> list[ast.stmt]:
    first = next(i for i, part in enumerate(target.elts) if isinstance(part, ast.Attribute))
    names = {part: f"{PART_LOCAL}{cx.fresh()}" for part in target.elts[first:]}
    parts: list[ast.expr] = [store_name(names[part], part) if part in names else part for part in target.elts]
    if unpacks_iterator(target.elts):
        unpack_iterator(parts)
    held = placed(ast.Assign([placed(ast.Tuple(parts, ast.Store()), target)], value), node)
    return [held, *(placed(ast.Assign([part], loaded(name, part)), part) for part, name in names.items())]


def stored_by_method(cx: FnCtxt, part: ast.expr) -> bool:
    return isinstance(part, ast.Attribute) and set_by_method(cx, part)


def changing_names(cx: FnCtxt, values: list[ast.expr]) -> set[str]:
    beside = cx.current().name.partition(LOCALS)[0] + LOCALS
    inner = {n for name, lifted in cx.lifted.items() if name.startswith(beside) for n in lifted.changes}
    named = {e.id: visible(cx, e) for e in values if isinstance(e, ast.Name)}
    return inner | {name for name, var in named.items() if var is not None and var.kind is Kind.GLOBAL}


def store_in_turn(cx: FnCtxt, s: ast.Assign, target: ast.Tuple) -> None:
    pairs = paired(target, s.value)
    if pairs is None:
        run_in_turn(cx, s, held_apart(cx, target, s.value, s))
    else:
        run_in_turn(cx, s, one_by_one(pairs, cx.fresh, changing_names(cx, [value for _, value in pairs])))


def taken_fields(s: ast.Assign, target: ast.Tuple) -> list[ast.stmt]:
    half = len(target.elts) // 2
    if half < 2 or not isinstance(s.value, ast.Tuple) or not len(s.value.elts) == len(target.elts) == 2 * half:
        return []
    names, places = target.elts[:half], target.elts[half:]
    olds, news = s.value.elts[:half], s.value.elts[half:]
    written = {name.id for name in names if isinstance(name, ast.Name)}
    apart = len(written) == half and written.isdisjoint(read_names(tuple_of(places, target)))
    settled = all(isinstance(new, ast.Constant) or empty_table(new) for new in news)
    given = all(is_field_path(place) and same_expression(place, old) for place, old in zip(places, olds, strict=True))
    if not (apart and settled and given):
        return []
    rows = zip(names, places, olds, news, strict=True)
    return [
        placed(ast.Assign([placed(ast.Tuple([name, place], ast.Store()), target)], tuple_of([old, new], s.value)), s)
        for name, place, old, new in rows
    ]


def two_and_two(s: ast.Assign, target: ast.Tuple) -> tuple[ast.expr, ast.expr, ast.expr, ast.expr] | None:
    if not isinstance(s.value, ast.Tuple) or len(target.elts) != 2 or len(s.value.elts) != 2:
        return None
    (first, second), (left, right) = target.elts, s.value.elts
    return first, second, left, right


def read_then_stored(s: ast.Assign, target: ast.Tuple) -> list[ast.stmt]:
    parts = two_and_two(s, target)
    if parts is None:
        return []
    name, place, old, new = parts
    given = isinstance(name, ast.Name) and is_field_path(place) and same_expression(place, old)
    if not given or not is_none(new) or {name.id} & read_names(place):
        return []
    return [placed(ast.Assign([part], value), s) for part, value in ((name, old), (place, new))]


def run_in_turn(cx: FnCtxt, s: ast.Assign, body: list[ast.stmt]) -> None:
    object.__setattr__(s, "__class__", Steps)
    steps = cast(Steps, s)
    steps.body = body
    del vars(steps)["targets"], vars(steps)["value"]
    stmt_Steps(cx, steps)


def read_into_fields(cx: FnCtxt, s: ast.Assign, target: ast.Tuple) -> bool:
    fields = [part for part in target.elts if isinstance(part, ast.Attribute)]
    if not fields or isinstance(s.value, ast.Tuple) or cx.enter.expr(cx, s.value, None, Mode.READ) != JSONV:
        return False
    return any(place_type(cx, part) != JSONV for part in fields)


def assign_tuple(cx: FnCtxt, s: ast.Assign, target: ast.Tuple) -> None:
    if any(stored_by_method(cx, part) for part in target.elts) or read_into_fields(cx, s, target):
        store_in_turn(cx, s, target)
    elif steps := taken_fields(s, target):
        run_in_turn(cx, s, steps)
    elif is_swap(cx, s):
        swap(cx, s)
    elif takes(cx, s, target):
        take(cx, s, target)
    elif steps := read_then_stored(s, target):
        run_in_turn(cx, s, steps)
    else:
        unpack(cx, s, target)


def empty_kind(e: ast.expr) -> str:
    if isinstance(e, ast.Call):
        return source_text(e.func)
    return "list" if isinstance(e, ast.List) else "dict"


def stmt_Assign(cx: FnCtxt, s: ast.Assign) -> None:
    if isinstance(s.targets[0], ast.Tuple):
        assign_tuple(cx, s, s.targets[0])
        return
    learn_store(cx, s.targets[0], s.value)
    if steps := stored_then_noted(cx, s):
        run_in_turn(cx, s, steps)
        return
    if set_property(cx, s.targets[0], s.value):
        return
    assign_value(cx, s.targets[0], s.value, None)
    chain = cx.chained.get(s.targets[0].id) if isinstance(s.targets[0], ast.Name) else None
    given = cx.types.get(s.value)
    if chain is not None and (given is None or not immutable(given)):
        text, shared = source_text(chain), empty_kind(s.value) if given is None else show(given)
        raise error_at(
            chain,
            Code.SHARED_REFERENCE,
            f"`{text}` makes every target one {shared} in CPython",
            help_only("assign each its own"),
        )


def stored_then_noted(cx: FnCtxt, s: ast.Assign) -> list[ast.stmt]:
    target = s.targets[0]
    if not isinstance(target, ast.Attribute) or not is_field_path(target) or AS_GIVEN in vars(target):
        return []
    base = owner_type(cx, target)
    if base is None or method_named(cx, base, NOTED + target.attr) is None or not validated_field(cx, target, base):
        return []
    owner = cx.bindings.copied(target.value)
    vars(target)[AS_GIVEN] = vars(owner)[AS_GIVEN] = True
    note = called_method(owner, NOTED + target.attr, [], target)
    return [placed(ast.Assign([target], s.value), s), placed(ast.Expr(note), s)]


def handle_owner(cx: FnCtxt, e: ast.expr) -> Type | None:
    held = owner_type(cx, e)
    if held is not None or not isinstance(e, ast.Attribute | ast.Subscript):
        return held
    asked = isinstance(e.value, ast.Call) or (isinstance(e.value, ast.Attribute) and is_place(e.value.value))
    read = cx.enter.expr(cx, e.value, None, Mode.READ) if asked else None
    return read if isinstance(read, ClassT) and read.rules.handle else None


def set_property(cx: FnCtxt, target: ast.expr, value: ast.expr) -> bool:
    if isinstance(target, ast.Subscript) and partial_kind(cx, target.value, ast.Dict) is not None:
        return False
    base = handle_owner(cx, target)
    decl = typed_decl(cx, base)
    if decl is not None and base is not None and isinstance(target, ast.Subscript):
        return typed_store(cx, target, base, decl, value)
    if base is not None and item_change(cx, target, base, "__setitem__", [value]):
        return True
    if base is None and item_change_within(cx, target, "set", [value]):
        return True
    setter = None if base is None else property_setter(cx, target, base)
    if base is None or setter is None or not isinstance(target, ast.Attribute):
        return False
    call = operator_call(cx, target, setter, [target.value, value], base)[0]
    cx.reflected.add(call)
    cx.rewrites[target] = Rewrite(call)
    return True


def property_setter(cx: FnCtxt, target: ast.expr, base: Type) -> str | None:
    if not isinstance(target, ast.Attribute) or method_named(cx, base, SETTER + target.attr) is None:
        return None
    if AS_GIVEN in vars(target):
        return None
    settable = getter_of(cx, target, base) is not None or validated_field(cx, target, base)
    return SETTER + target.attr if settable else None


def validated_field(cx: FnCtxt, target: ast.Attribute, base: Type) -> bool:
    if not isinstance(base, ClassT | DynT) or target.attr not in cx.classes[base.name].fields:
        return False
    return not cx.current().node.name.startswith(("__init__", SETTER, *cx.libraries.fills))


def item_change(cx: FnCtxt, target: ast.expr, base: Type, name: str, values: list[ast.expr]) -> bool:
    if not isinstance(target, ast.Subscript) or method_named(cx, base, name) is None:
        return False
    if isinstance(target.slice, ast.Slice):
        cx.rewrites[target] = Rewrite(sliced_call(cx, target, name, values, base)[0])
        return True
    call = set_through(cx, target, base, name, [target.slice, *values])
    if values:
        cx.reflected.add(call)
    return True


def set_through(cx: FnCtxt, target: ast.Subscript, base: Type, name: str, given: list[ast.expr]) -> ast.Call:
    call, _ = operator_call(cx, target, name, [target.value, *given], base)
    cx.rewrites[target] = Rewrite(call)
    return call


def is_swap(cx: FnCtxt, s: ast.Assign) -> bool:
    target, value = s.targets[0], s.value
    return (
        isinstance(target, ast.Tuple)
        and isinstance(value, ast.Tuple)
        and len(target.elts) == len(value.elts) == 2
        and all(is_variable_place(cx, e) for e in target.elts)
        and same_expression(target.elts[0], value.elts[1])
        and same_expression(target.elts[1], value.elts[0])
        and not stored_roots(target.elts) & index_names(target.elts)
        and not (may_overlap(target.elts) and all(immutable(place_type(cx, e)) for e in target.elts))
    )


def may_overlap(places: list[ast.expr]) -> bool:
    paths = [access_path(e) for e in places]
    within = [path[-2] for path in paths if len(path) > 1]
    apart = len(within) == 2 and same_expression(paths[0][0], paths[1][0]) and not same_expression(*within)
    return apart and any(isinstance(n, ast.Subscript) for path in paths for n in path)


def takes(cx: FnCtxt, s: ast.Assign, target: ast.Tuple) -> bool:
    parts = two_and_two(s, target)
    if parts is None:
        return False
    into, place, old, new = parts
    if not is_variable_place(cx, into) or isinstance(place, ast.Name) or not is_variable_place(cx, place):
        return False
    owner = access_path(into)[0]
    if not isinstance(owner, ast.Name) or not (isinstance(into, ast.Name) or is_field_path(into)):
        return False
    apart = same_expression(place, old) and owner.id not in read_names(place) and not impure(place)
    settled = empty_set(new) or not impure(new) or out_of_reach(cx, place, new)
    return apart and settled and not immutable(place_type(cx, place))


def out_of_reach(cx: FnCtxt, place: ast.expr, new: ast.expr) -> bool:
    owner = access_path(place)[0]
    var = variable(cx, owner)[1] if isinstance(owner, ast.Name) and is_field_path(place) else None
    return var is not None and var.kind is not Kind.GLOBAL and not read_names(owner) & read_names(new)


def take(cx: FnCtxt, s: ast.Assign, target: ast.Tuple) -> None:
    assert isinstance(s.value, ast.Tuple)
    (name, place), new = target.elts, s.value.elts[1]
    known = known_of(cx, place)
    note_change(cx, place)
    t = place_type(cx, place)
    check_writable(cx, place)
    require_assignable(new, expr(cx, new, t, Mode.OWN), t)
    cx.destructures[s] = Destructure.TAKE
    if not isinstance(name, ast.Name):
        note_change(cx, name)
        return store_part(cx, name, place, t)
    note_change(cx, name)
    var = variable(cx, name)[1]
    require_replaceable(name, var)
    kinds = (Kind.LOCAL, Kind.OWN, Kind.INOUT)
    if var is not None and (var.type != t or not fits(t, var.type) or var.kind not in kinds):
        raise mismatch(name, t, name.id, var.type)
    bind_local(cx, name, var, t)
    cx.exchanged[s] = known_as(cx, name, known)


def splits(cx: FnCtxt, s: ast.Assign, target: ast.Tuple) -> bool:
    value = s.value
    if not isinstance(value, ast.Tuple) or s in cx.unpacked or len(value.elts) != len(target.elts):
        return False
    names = plain_names(target.elts)
    if len(names) != len(target.elts) or len(set(names)) != len(names):
        return False
    if any(read_names(part) & {*names[:i]} for i, part in enumerate(value.elts)):
        return False
    calm = all(
        isinstance(e, ast.Constant | ast.Name)
        or counts(cx, e)
        or is_field_path(e)
        or is_part(cx, e, value.elts[0])
        or stays(cx, e)
        for e in value.elts[1:]
    )
    lent = any(any(each_leaf(cx, item, partial(lent_whole, cx))) for item in value.elts)
    return lent and (calm or bound_only_here(cx, names))


def counts(cx: FnCtxt, e: ast.expr) -> bool:
    if isinstance(e, ast.BinOp):
        return isinstance(e.op, ast.Add | ast.Sub | ast.Mult) and counts(cx, e.left) and counts(cx, e.right)
    var = variable(cx, e)[1] if isinstance(e, ast.Name) else None
    return type(getattr(e, "value", None)) is int if var is None else var.type == INT


def bound_only_here(cx: FnCtxt, names: list[str]) -> bool:
    node = cx.current().node
    if not any(isinstance(n, ast.Try) for n in own_nodes(node)):
        return True
    found = Counter(n.id for n in own_nodes(node) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store))
    return all(found[name] == 1 and name not in parameter_names(node.args) for name in names)


def lent_whole(cx: FnCtxt, item: ast.expr) -> bool:
    if isinstance(item, ast.Attribute) and is_variable_place(cx, item):
        t = place_type(cx, item)
        return immovable(cx, item) and lendable_type(present(t) or t)
    return lendable_part(cx, item) or (isinstance(item, ast.Call) and lends(cx, item))


def stays(cx: FnCtxt, e: ast.expr) -> bool:
    if isinstance(e, ast.Call):
        return lends(cx, e) and not any(map(impure, [*e.args, *(k.value for k in e.keywords)]))
    return isinstance(e, ast.Subscript) and not impure(e) and is_variable_place(cx, e)


def is_part(cx: FnCtxt, e: ast.expr, first: ast.expr) -> bool:
    if not isinstance(e, ast.Subscript) or not isinstance(e.slice, ast.Constant):
        return False
    beside = isinstance(first, ast.Subscript) and same_expression(e.value, first.value) and is_place(e.value)
    if not beside and not isinstance(e.value, ast.Name):
        return False
    return not impure(e.value) and is_variable_place(cx, e.value) and sequenced(place_type(cx, e.value))


def only_read(cx: FnCtxt, value: ast.expr) -> bool:
    var = variable(cx, value)[1] if isinstance(value, ast.Name) else None
    return var is not None and var.kind is Kind.READ and lendable_type(var.type)


def lent_parts(cx: FnCtxt, s: ast.Assign, target: ast.Tuple) -> ast.Tuple | None:
    value = s.value
    if not is_place(value) or impure(value) or not (lendable_part(cx, value) or only_read(cx, value)):
        return None
    t = place_type(cx, value)
    if not isinstance(t, TupleT) or len(parts_of(t)) != len(target.elts):
        return None
    parts = [
        ast.Subscript(read_again(cx, value), placed(ast.Constant(i), value), ast.Load())
        for i in range(len(target.elts))
    ]
    return placed(ast.Tuple([placed(part, value) for part in parts], ast.Load()), value)


def split_parts(cx: FnCtxt, s: ast.Assign, target: ast.Tuple) -> None:
    assert isinstance(s.value, ast.Tuple)
    for part, elem in zip(target.elts, s.value.elts, strict=True):
        assign_value(cx, part, elem, None)
    cx.types[s.value] = TupleT(tuple(cx.types[part] for part in target.elts))
    cx.uses[s.value] = Mode.OWN
    cx.destructures[s] = Destructure.SPLIT


def unpacked_value(cx: FnCtxt, s: ast.Assign, target: ast.Tuple, expected: TupleT | None) -> Type:
    try:
        return expr(cx, s.value, expected, Mode.OWN)
    except CompileError:
        found = None if expected is None else new_type_of(cx, s.value)
        if expected is None or not isinstance(found, TupleT) or not isinstance(s.value, ast.Tuple):
            raise
        for part, value, t, declared in zip(target.elts, s.value.elts, found.elems, expected.elems, strict=True):
            if isinstance(part, ast.Name) and not same_kind(t, declared) and not wrapped_by(t, declared):
                raise rebinding(cx, part, value, t, declared) from None
        raise


def unpack(cx: FnCtxt, s: ast.Assign, target: ast.Tuple) -> None:
    if s in cx.unpacked:
        cx.base_calls.add(s.value)
    s.value = named_columns(cx, s.value, len(target.elts))
    s.value = lent_parts(cx, s, target) or any_parts(cx, s.value, len(target.elts))
    if splits(cx, s, target):
        split_parts(cx, s, target)
        return
    known = [target_type(cx, e) for e in target.elts]
    expected = TupleT(tuple(t for t in known if t is not None)) if None not in known else None
    cx.unpackable.add(s.value)
    if target.elts and unpacks_iterator(target.elts):
        cx.at_most[s.value] = len(target.elts) + 1
    t = unpacked_value(cx, s, target, None if s in cx.unpacked else expected)
    if t in TEXTS:
        s.value = listed_over(cx, s.value, t, "list")
        return unpack(cx, s, target)
    if of_any_length(t) and immutable(t.elem):
        expr(cx, s.value, t, Mode.READ)
    elems = (t.elem,) * len(target.elts) if of_any_length(t) else unpacked_fields(cx, s, t)
    if len(elems) != len(target.elts):
        raise wrong_count(s, t, len(target.elts)).advised(unpacked_after(cx, s, t))
    values = s.value.elts if isinstance(s.value, ast.Tuple) and len(s.value.elts) == len(elems) else target.elts
    bind_parts(cx, target, values, elems)
    cx.destructures[s] = Destructure.ITEMS if of_any_length(t) else Destructure.UNPACK


def unpacked_after(cx: FnCtxt, s: ast.Assign, t: Type) -> Fix | None:
    if isinstance(t, OptT):
        return held_help(cx, s.value, t)
    return in_a_list(s.value, t) if loopable(cx, t) and not sequenced(t) else None


def bind_parts(cx: FnCtxt, target: ast.Tuple, values: list[ast.expr], elems: tuple[Type, ...]) -> None:
    for part, elem in zip(target.elts, elems, strict=True):
        if isinstance(part, ast.Name) and starts_as_none(cx, part):
            note_given(cx, part, elem)
    for part, value, elem in zip(target.elts, values, elems, strict=True):
        if not isinstance(part, ast.Name):
            store_part(cx, part, value, elem)
            continue
        note_change(cx, part)
        optional = learned_type(cx, part, variable(cx, part)[1])
        if isinstance(optional, OptT) and wrapped_by(elem, optional):
            bind_local(cx, part, None, optional)
        var = variable(cx, part)[1]
        if var is not None:
            unpack_over(cx, part, value, var, elem)
        bind_local(cx, part, var, elem)


def unpack_over(cx: FnCtxt, part: ast.Name, value: ast.expr, var: Var, elem: Type) -> None:
    require_replaceable(part, var)
    if var.kind not in (Kind.LOCAL, Kind.READ, Kind.OWN, Kind.INOUT) or misfit(value, elem, var.type):
        raise rebinding(cx, part, None, elem, var.type)
    if var.type == elem:
        try:
            kept_apart(cx, part, elem, var.type)
        except CompileError:
            raise rebinding(cx, part, None, elem, var.type) from None
        return
    if var.type == NONE:
        remember_optional(cx, part, elem)
    if not wrapped_by(elem, var.type):
        raise rebinding(cx, part, None, elem, var.type)
    assert isinstance(var.type, OptT | UnionT)
    cx.wraps[part] = var.type


def unpacked_fields(cx: FnCtxt, s: ast.Assign, t: Type) -> tuple[Type, ...]:
    if isinstance(t, ClassT) and s in cx.unpacked:
        return tuple(cx.classes[t.name].fields.values())
    return parts_of(t) if sequenced(t) else ()


def target_type(cx: FnCtxt, target: ast.expr) -> Type | None:
    if isinstance(target, ast.Name):
        var = None if starts_as_none(cx, target) else variable(cx, target)[1]
        return None if var is None or var.type == NONE else var.type
    if (
        not isinstance(target, ast.Attribute | ast.Subscript)
        or not is_variable_place(cx, target)
        or partial_kind(cx, target.value, ast.Dict) is not None
    ):
        raise error_at(target, Code.INVALID_ASSIGNMENT, "a tuple assigns variables, fields and list or dict items")
    return place_type(cx, target)


def store_part(cx: FnCtxt, target: ast.expr, value: ast.expr, t: Type) -> None:
    place = writable_place(cx, target)
    if misfit(value, t, place):
        raise unassignable(target, t, place, f"`{source_text(target)}`")
    require_assignable(target, t, place)
    cx.types[target] = t


def known_of(cx: FnCtxt, given: ast.expr) -> Narrowed:
    held = path_key(cx, given)
    return {kind: cx.narrowed[f"{held}{kind}"] for kind in ("", ASSIGNED, MEMBERS) if f"{held}{kind}" in cx.narrowed}


def known_as(cx: FnCtxt, name: ast.expr, known: Narrowed) -> Narrowed:
    key = path_key(cx, name)
    return {} if key is None else {f"{key}{kind}": t for kind, t in known.items()}


def read_whole(cx: FnCtxt, place: ast.expr, t: Type) -> Type:
    cx.types[place] = cx.unwrapped.pop(place, t)
    return cx.types[place]


def swap(cx: FnCtxt, s: ast.Assign) -> None:
    target = s.targets[0]
    assert isinstance(target, ast.Tuple)
    if any(isinstance(n, ast.Call) for n in walk(target)):
        raise error_at(s, Code.INVALID_ASSIGNMENT, "the places in a swap cannot contain calls")
    left, right = target.elts
    note_change(cx, left)
    note_change(cx, right)
    lt, rt = place_type(cx, left), place_type(cx, right)
    check_writable(cx, left)
    check_writable(cx, right)
    if lt != rt:
        lt, rt = read_whole(cx, left, lt), read_whole(cx, right, rt)
    kept = [required_type(cx.unwrapped.get(e, t)) for e, t in ((left, lt), (right, rt))]
    if lt != rt or not (fits(lt, kept[1]) and fits(rt, kept[0])):
        raise error_at(s, Code.INVALID_ASSIGNMENT, f"cannot swap {show(lt)} with {show(rt)}")
    cx.destructures[s] = Destructure.SWAP
    cx.exchanged[s] = {**known_as(cx, right, known_of(cx, left)), **known_as(cx, left, known_of(cx, right))}


def set_by_method(cx: FnCtxt, target: ast.expr) -> bool:
    base = handle_owner(cx, target)
    if base is None:
        return False
    if isinstance(target, ast.Subscript):
        return all(method_named(cx, base, name) is not None for name in ("__getitem__", "__setitem__"))
    return property_setter(cx, target, base) is not None


def augmented_assignment(cx: FnCtxt, s: ast.AugAssign) -> None:
    target, right = s.target, s.value
    read = read_again(cx, target)
    parts = list(zip(access_path(target), access_path(read), strict=True))
    value = placed(ast.BinOp(read, s.op, right), s)
    object.__setattr__(s, "__class__", ast.Assign)
    assign = cast(ast.Assign, s)
    targets: list[ast.expr] = [target]
    assign.targets, assign.value, assign.type_comment = targets, value, None
    del vars(assign)["target"], vars(assign)["op"]
    stmt_Assign(cx, assign)
    cx.once[assign] = evaluated_once(cx, parts, right)


def evaluated_once(cx: FnCtxt, parts: list[tuple[ast.expr, ast.expr]], value: ast.expr) -> Once:
    owners = parts[:-1]
    by_library = any(library_type(cx, cx.types.get(part)) for part, _ in owners)
    held = [i for i, (part, _) in enumerate(owners) if runs_code(cx, part)]
    if not by_library and (held or any(isinstance(part, ast.Subscript) for part, _ in owners)):
        held = [len(owners) - 1]
    walked = parts[held[-1] + 1 :] if held else parts
    keys = [
        (p.slice, r.slice)
        for p, r in walked
        if isinstance(p, ast.Subscript) and isinstance(r, ast.Subscript) and p not in cx.tuple_indexes
    ]
    return Once([owners[i] for i in held], [pair for pair in keys if key_once(cx, pair[0], value)])


def runs_code(cx: FnCtxt, part: ast.expr) -> bool:
    if not is_place(part) or part in cx.entered:
        return True
    return calls_method(cx, part)


def calls_method(cx: FnCtxt, part: ast.expr) -> bool:
    by_library = isinstance(part, ast.Subscript) and library_type(cx, cx.types.get(part.value))
    return (part in cx.rewrites or part in cx.lookups) and not by_library


def makes(cx: FnCtxt, e: ast.expr) -> bool:
    return any(isinstance(n, ast.expr) and (isinstance(n, ast.Call) or calls_method(cx, n)) for n in walk(e))


def twins_once(cx: FnCtxt, twins: Twins) -> dict[ast.stmt | ast.expr, Once]:
    held = {e: [same for same in groups if makes(cx, same[0])] for e, groups in twins.items()}
    return {e: Once(same, changed=cx.uses.get(same[0][0]) is Mode.INOUT) for e, same in held.items() if same}


def key_once(cx: FnCtxt, key: ast.expr, value: ast.expr) -> bool:
    if isinstance(key, ast.Constant):
        return False
    computed = any(isinstance(n, ast.expr) and n in cx.rewrites for n in walk(key))
    if computed or not isinstance(key, ast.Name | ast.Attribute):
        return True
    var = named_variable(cx, key)
    if not isinstance(key, ast.Name) or var is None or var.kind is Kind.GLOBAL or is_copy(var.type):
        return impure(value)
    return gives_another(cx, key, value) or lends_to_change(cx, key, value)


def lends_to_change(cx: FnCtxt, name: ast.Name, value: ast.expr) -> bool:
    lent = [n for n in walk(value) if isinstance(n, ast.Name) and cx.uses.get(n) is Mode.INOUT]
    return is_among(cx, name, lent)


def operator_augmented(cx: FnCtxt, s: ast.AugAssign) -> bool:
    method = BINARY.get(type(s.op))
    t = None if method is None else changed_type(cx, s.target)
    if method is None or t is None:
        return False
    optional = isinstance(t, OptT) and not isinstance(s.target, ast.Subscript)
    known = optional and not isinstance(cx.narrowed.get(path_key(cx, s.target) or "", t), OptT)
    return known or (isinstance(t, ClassT | DynT) and method_named(cx, t, method) is not None)


def changed_type(cx: FnCtxt, target: ast.expr) -> Type | None:
    if not isinstance(target, ast.Subscript):
        return place_type(cx, target)
    base = owner_type(cx, target)
    if isinstance(target.slice, ast.Slice) or isinstance(base, VarTupleT):
        return None
    return base.elem if isinstance(base, ListT) else base.value if isinstance(base, DictT) else None


def keep_root(cx: FnCtxt, s: ast.AugAssign) -> None:
    root = access_path(s.target)[0]
    if not isinstance(root, ast.Name) or not gives_another(cx, root, s.value):
        return
    if root is not s.target or not is_copy(place_type(cx, root)):
        raise error_at(
            s.value,
            Code.INVALID_ASSIGNMENT,
            f"this gives `{root.id}` another value before `{source_text(s.target)}` is changed",
            help_only(f"assign `{root.id}` in a statement of its own"),
        )


def item_getter(cx: FnCtxt, target: ast.expr, base: Type) -> Func | None:
    by_name = isinstance(target, ast.Attribute)
    return getter_of(cx, target, base) if by_name else method_named(cx, base, "__getitem__")


def updated_type(cx: FnCtxt, target: ast.expr) -> Type | None:
    base = owner_type(cx, target)
    getter = None if base is None else item_getter(cx, target, base)
    if getter is not None:
        return getter.returned if set_by_method(cx, target) else None
    t = changed_type(cx, target)
    key = None if isinstance(target, ast.Subscript) else path_key(cx, target)
    return t if key is None or t is None else cx.narrowed.get(key, t)


def updating_method(cx: FnCtxt, s: ast.AugAssign) -> str | None:
    name, t = UPDATING[type(s.op)], updated_type(cx, s.target)
    if not isinstance(t, ClassT | DynT):
        return None
    if method_named(cx, t, name) is not None:
        return name
    if name in cx.errors.members:
        raise CompileError()
    return None


def require_one_holder(cx: FnCtxt, target: ast.expr) -> None:
    base = owner_type(cx, target)
    if base is None or not set_by_method(cx, target):
        return
    if isinstance(target, ast.Subscript) and held_by_library(cx, target.value) is not target.value:
        return
    getter, shown = item_getter(cx, target, base), source_text(target)
    lent = getter is None or getter.lends
    after = "" if lent else f", then store it: `{shown} = item`"
    raise error_at(
        target,
        Code.INVALID_ASSIGNMENT,
        f"`{shown}` is set by a method, which would be given the object that is already there",
        help_only(f"give it a name first, `item = {shown}`, and change `item`{after}"),
    )


def update_in_place(cx: FnCtxt, s: ast.AugAssign, name: str) -> None:
    require_one_holder(cx, s.target)
    call = called_method(read_again(cx, s.target), name, [s.value], s)
    write_as(call, placed(ast.AugAssign(s.target, s.op, s.value), s))
    object.__setattr__(s, "__class__", ast.Expr)
    step = cast(ast.Expr, s)
    step.value = call
    del vars(step)["target"], vars(step)["op"]
    cx.discarded.add(call)
    expr(cx, call, None, Mode.OWN)


def regrown(cx: FnCtxt, s: ast.AugAssign, place: Type, result: Type) -> CompileError:
    kept = f"annotate it `{show(plain(place))}` where it gets its first value"
    fix = help_only(kept) if result == place else None
    if (place, result) == (INT, FLOAT):
        fix = turned_float(cx, s.target)
    message = f"this would change the type from {show(place)} to {show(result)}"
    return error_at(s, Code.INVALID_ASSIGNMENT, message, fix)


def stmt_AugAssign(cx: FnCtxt, s: ast.AugAssign) -> None:
    keep_root(cx, s)
    if isinstance(s.target, ast.Attribute):
        learn_joined(cx, s.target, s.value, "update" if isinstance(s.op, ast.BitOr) else "extend")
    typed_augmented(cx, s.target)
    updating = updating_method(cx, s)
    if updating is not None:
        update_in_place(cx, s, updating)
        return
    if set_by_method(cx, s.target) or operator_augmented(cx, s) or path_within(cx, s.target) is not None:
        augmented_assignment(cx, s)
        return
    cx.grown.add(s.target)
    note_change(cx, s.target)
    place = place_type(cx, s.target)
    target = plain(place)
    check_writable(cx, s.target)
    require_same_target(cx, s.target, s.value)
    joined = (isinstance(target, ListT) and isinstance(s.op, ast.Add)) or (
        isinstance(target, DictT) and isinstance(s.op, ast.BitOr)
    )
    taken = joined and not only_lends(cx, target, s.value)
    if isinstance(s.op, ast.BitAnd | ast.Sub):
        read_beside(cx, target, s.value)
    value = held_value(cx, s.value, expr(cx, s.value, target, Mode.OWN if taken else Mode.READ))
    listed = joined and type(target) is ListT and type(value) is not ListT
    if listed and loopable(cx, value):
        s.value = listed_over(cx, s.value, value, "+=")
        value = expr(cx, s.value, target, Mode.READ)
    if reflected_method(cx, s, target, value):
        augmented_assignment(cx, s)
        return
    result = target if taken and value == target else binop_type(cx, s.op, target, value, s)
    if result != target or not fits(plain(result), place):
        raise regrown(cx, s, place, plain(result))


def stmt_Delete(cx: FnCtxt, s: ast.Delete) -> None:
    for target in s.targets:
        if isinstance(target, ast.Name):
            deleted_name(cx, target, s)
        elif isinstance(target, ast.Subscript):
            deleted(cx, target)
        else:
            raise error_at(s, Code.INVALID_INDEX, "`del` removes a variable, a dict key, a list item or a slice")


def deleted_name(cx: FnCtxt, target: ast.Name, s: ast.Delete) -> None:
    var = variable(cx, target)[1]
    if var is None:
        message = f"`{target.id}` is not a variable of this function, so `del` finds nothing"
        whole = cx.current().name == INIT and len(s.targets) == 1
        fix = Fix("take it out", Applicability.UNSAFE, (removed(cx.errors.text_at(s), s),)) if whole else None
        raise error_at(target, Code.UNRESOLVED_REFERENCE, message, fix)
    if var.kind not in DELETABLE and not target.id.startswith("$"):
        what = f"{var.kind.value} `{target.id}`"
        message = f"`del` removes a local variable or a parameter, not {what}"
        raise error_at(target, Code.INVALID_ASSIGNMENT, message)
    kill_paths(cx, set(), {path_key(cx, target)})
    cx.types[target] = var.type


def deleted(cx: FnCtxt, target: ast.Subscript) -> None:
    base = handle_owner(cx, target)
    decl = typed_decl(cx, base)
    if decl is not None:
        typed_delete(cx, target, decl)
        return
    if base is not None and item_change(cx, target, base, "__delitem__", []):
        return
    if base is None and item_change_within(cx, target, "unset", []):
        return
    if isinstance(target.slice, ast.Slice):
        slice_target(cx, target)
        return
    t = changed_owner(cx, target)
    if isinstance(t, ListT):
        cx.types[target] = list_item(cx, t, target.slice)
        return
    if not isinstance(t, DictT):
        raise error_at(target, Code.INVALID_INDEX, f"`del` removes a dict key or a list item, got {show(t)}")
    key_of(cx, t, target.slice)
    cx.types[target] = t.value
