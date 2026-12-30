import ast
import string

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.middle.near_names import near_fix
from typethon.middle.program import Enumeration, Func, Rewrite
from typethon.middle.shared_copies import copied_items
from typethon.middle.types import (
    EXCEPTION,
    FLOAT,
    INT,
    JSONV,
    NONE,
    STR,
    TEXTS,
    EnumT,
    ListT,
    Mode,
    NamedT,
    OpaqueT,
    OptT,
    TupleT,
    Type,
    item_type,
    lendable_type,
    named_fields,
    parts_of,
    repeated_item,
    sequenced,
    shared_items,
    show,
)
from typethon.syntax.expressions import int_literal, takes_slice
from typethon.syntax.new_nodes import called, called_method, part_of
from typethon.typeck.any_lending import LENT, holds_any
from typethon.typeck.any_paths import any_entry
from typethon.typeck.arguments import rewritten_call
from typethon.typeck.distinct import distinct_attribute, distinct_of
from typethon.typeck.enum_calls import lifted_property
from typethon.typeck.exception_values import exception_attribute, reads_tested
from typethon.typeck.instance_tests import type_name
from typethon.typeck.iteration import items_listed
from typethon.typeck.library_objects import keyed_by_loop
from typethon.typeck.lineage import getter_of, method_named, of_library
from typethon.typeck.method_calls import base_type, operator_call, rewrite_as, sliced_call
from typethon.typeck.method_values import function_from
from typethon.typeck.narrowing import narrow, path_key, require_known_path
from typethon.typeck.native_calls import module_value
from typethon.typeck.none_arguments import filled_bounds
from typethon.typeck.number_methods import FLOAT_METHODS, INT_METHODS
from typethon.typeck.open_fields import learn_expected
from typethon.typeck.open_objects import is_open
from typethon.typeck.open_steps import open_part
from typethon.typeck.other_defaults import first_or_none
from typethon.typeck.places import (
    called_on_object,
    enum_named,
    exception_object,
    is_variable_place,
    lends,
    member_type,
    reads_property,
    slice_bounds,
)
from typethon.typeck.record_methods import class_fields, record_fields
from typethon.typeck.returns import lent_value
from typethon.typeck.state import FnCtxt
from typethon.typeck.templates import Uses, define
from typethon.typeck.tuple_items import picked_item
from typethon.typeck.typed_dict_calls import typed_read
from typethon.typeck.union_members import by_member
from typethon.typeck.variables import CLASS_PATH, is_type_call

TESTED = string.Template("""def ttw__tested(value: own[$item | None]) -> $item:
    assert value is not None
    return value
""")


def list_slice(cx: FnCtxt, e: ast.Subscript, base: ListT) -> Type:
    index_bounds(cx, e, "list")
    apart = takes_items(cx, e, base) or e in cx.only_read or e.value in cx.opened_reads
    if not apart and holds_any(base):
        return sliced_any(cx, e, base)
    return base if apart or lends_slice(cx, e, base) else copied_items(base, e, "`xs[a:b]`")


def sliced_any(cx: FnCtxt, e: ast.Subscript, base: Type) -> Type:
    whole = cx.bindings.copied(e)
    cx.only_read.add(whole)
    cx.any_copied.append((e.value, True))
    return rewritten_call(cx, e, called(LENT[type(base)], [whole], e))


def tuple_slice(cx: FnCtxt, e: ast.Subscript, base: Type) -> Type:
    assert isinstance(e.slice, ast.Slice)
    values = [literal_bound(b) for b in (e.slice.lower, e.slice.upper, e.slice.step)]
    if values[2] == 0:
        raise error_at(e, Code.INVALID_INDEX, "slice step cannot be zero")
    parts = parts_of(base)
    kept = tuple(range(len(parts))[slice(*values)])
    if not kept:
        raise error_at(
            e,
            Code.INVALID_INDEX,
            f"this slice of {show(base)} has no items, and a tuple of fixed length is never empty",
            help_only("use a `tuple[T, ...]`, which can be empty"),
        )
    picked = TupleT(tuple(parts[i] for i in kept))
    cx.tuple_slices[e] = kept
    cx.fresh_subscripts.add(e)
    return copied_items(picked, e, "`t[a:b]`")


def literal_bound(b: ast.expr | None) -> int | None:
    if b is None:
        return None
    value = int_literal(b)
    if value is None:
        raise error_at(
            b,
            Code.INVALID_INDEX,
            "a slice of a tuple needs int literals, as its length is its type",
            help_only("annotate it `tuple[T, ...]` to slice with any int"),
        )
    return value


def subscripted(cx: FnCtxt, e: ast.Subscript) -> ast.expr:
    source = keyed_by_loop(cx, e)
    base = base_type(cx, source) if isinstance(e.slice, ast.Call) and e.slice in cx.keyed else None
    if isinstance(base, TupleT) and repeated_item(base) is not None:
        return items_listed(cx, source, base)
    return source


def infer_Attribute(cx: FnCtxt, e: ast.Attribute | ast.Subscript, expected: Type | None, use: Mode) -> Type:
    named = named_attribute(cx, e) or function_from(cx, e, expected, use) or first_or_none(cx, e, use)
    if named is not None:
        return named
    module_value(cx, e)
    require_known_path(cx, e)
    if isinstance(e, ast.Attribute):
        reads_tested(cx, e)
        learn_expected(cx, e, expected)
    else:
        e.value = subscripted(cx, e)
    base = base_type(cx, e.value)
    made = open_part(cx, e, base, expected) if is_open(base) else made_attribute(cx, e, base)
    made = picked_item(cx, e, base) if made is None else made
    if made is None and isinstance(e, ast.Attribute) and isinstance(e.ctx, ast.Load) and use is not Mode.INOUT:
        made = by_member(cx, e, e.value, base, use)
    if made is not None:
        return made
    if isinstance(e, ast.Subscript) and base in TEXTS and e not in cx.entered:
        index_bounds(cx, e, "string" if base == STR else "bytes")
        return base if isinstance(e.slice, ast.Slice) else item_type(base) or base
    if takes_slice(e) and isinstance(base, ListT):
        return list_slice(cx, e, base)
    if takes_slice(e) and sequenced(base):
        return tuple_slice(cx, e, base)
    found = member_type(cx, e, base)
    return typed_read(cx, e, base, found) if isinstance(e, ast.Attribute) else found


def lends_slice(cx: FnCtxt, e: ast.Subscript, base: ListT) -> bool:
    part = e.slice
    if e not in cx.viewable or not isinstance(part, ast.Slice) or part.step is not None:
        return False
    if type(base) is not ListT or not shared_items(base) or not lendable_type(base.elem):
        return False
    if not (lent_value(cx, e.value) or is_variable_place(cx, e.value)):
        return False
    cx.lent_items.add(e)
    return True


def takes_items(cx: FnCtxt, e: ast.Subscript, base: ListT) -> bool:
    if e in cx.recut and shared_items(base):
        cx.enter.expr(cx, e.value, None, Mode.INOUT)
        cx.taken_slices.add(e)
        return True
    if not shared_items(base) or not made_here(cx, e.value):
        return False
    cx.uses[e.value] = Mode.OWN
    cx.taken_slices.add(e)
    return True


def made_here(cx: FnCtxt, value: ast.expr) -> bool:
    if value in cx.taken_slices:
        return True
    if not isinstance(value, ast.Call | ast.Await | ast.ListComp) or value in cx.opened_reads:
        return False
    return value not in cx.lookups and not lent_value(cx, value) and not lends(cx, value)


def named_attribute(cx: FnCtxt, e: ast.expr) -> Type | None:
    if not isinstance(e, ast.Attribute):
        return None
    if e.attr in ("__name__", CLASS_PATH) and is_type_call(cx, e.value):
        return type_name(cx, e)
    enum = enum_named(cx, e)
    return class_fields(cx, e) if enum is None else enum_member(cx, e, enum)


def made_attribute(cx: FnCtxt, e: ast.expr, base: Type) -> Type | None:
    kind = distinct_of(cx, base)
    if isinstance(e, ast.Attribute) and kind is not None:
        return distinct_attribute(cx, e, base, kind)
    getter = getter_of(cx, e, base)
    if isinstance(e, ast.Subscript) and method_named(cx, base, "__getitem__") is not None:
        return item_call(cx, e, base)
    if not isinstance(e, ast.Attribute):
        return numbered_field(cx, e, base) if isinstance(e, ast.Subscript) else None
    if getter is not None:
        return tested_property(cx, e, getter) or rewrite_lent(cx, e, operator_call(cx, e, e.attr, [e.value], base)[0])
    return value_attribute(cx, e, base)


def numbered_field(cx: FnCtxt, e: ast.Subscript, base: Type) -> Type | None:
    fields, at = list(named_fields(base)) if sequenced(base) else [], int_literal(e.slice)
    if isinstance(base, TupleT) or at is None or not -len(fields) <= at < len(fields):
        return None
    read = part_of(e.value, fields[at], e)
    cx.enter.expr(cx, read, None, Mode.READ)
    return rewrite_as(cx, e, Rewrite(read))


def tested_property(cx: FnCtxt, e: ast.Attribute, getter: Func) -> Type | None:
    key, t = path_key(cx, e), getter.ret
    known = None if key is None else cx.narrowed.get(key)
    if key is None or known in (None, NONE) or e.attr not in cx.libraries.steady or not of_library(getter):
        return None
    if not isinstance(t, OptT) or getter.lends:
        return None
    name = define(Uses(cx, e), f"$tested({show(t)})", TESTED.substitute(item=show(t.inner)), [t])
    del cx.narrowed[key]
    found = rewritten_call(cx, e, called(name, [cx.bindings.copied(e)], e))
    narrow(cx, {key: known})
    return found


def value_attribute(cx: FnCtxt, e: ast.Attribute, base: Type) -> Type | None:
    if isinstance(base, OpaqueT):
        return opaque_attribute(cx, e, base)
    if isinstance(base, NamedT):
        return lifted_property(cx, e, base) or record_fields(cx, e, base)
    if base == EXCEPTION or exception_object(cx, e, base):
        return exception_attribute(cx, e, base)
    return enum_attribute(cx, e, base) if isinstance(base, EnumT) else number_attribute(cx, e, base)


def opaque_attribute(cx: FnCtxt, e: ast.Attribute, base: OpaqueT) -> Type | None:
    rules = base.rules
    if reads_property(e, base):
        return rewritten_call(cx, e, called_method(e.value, rules.properties[e.attr], [], e))
    if not rules.attributes or e.attr in rules.fields:
        return None
    step = rules.attributes.get(e.attr)
    if step is None:
        has = rules.holds or f"a {base.name} has {' and '.join(f'`{name}`' for name in rules.attributes)}"
        raise error_at(e, Code.UNRESOLVED_ATTRIBUTE, f"{has}, not `{e.attr}`")
    cx.enter.expr(cx, e.value, None, Mode.READ)
    return step[0]


def item_call(cx: FnCtxt, e: ast.Subscript, base: Type) -> Type:
    if e in cx.entered and base == JSONV:
        return any_entry(cx, e)
    if e in cx.entered:
        called_on_object(cx, e)
    sliced = isinstance(e.slice, ast.Slice)
    name = "__getitem__"
    call, _ = sliced_call(cx, e, name, [], base) if sliced else operator_call(cx, e, name, [e.value, e.slice], base)
    cx.fresh_subscripts.add(e)
    return rewrite_lent(cx, e, call)


def rewrite_lent(cx: FnCtxt, e: ast.expr, call: ast.Call) -> Type:
    cx.lookups |= {e} if call in cx.lookups else set()
    return rewrite_as(cx, e, Rewrite(call))


def enum_member(cx: FnCtxt, e: ast.Attribute, enum: Enumeration) -> Type:
    if e.attr not in enum.members:
        fix = near_fix(cx.errors, e, e.attr, enum.members)
        raise error_at(e, Code.UNRESOLVED_ATTRIBUTE, f"`{enum.name}` has no member `{e.attr}`", fix)
    if not isinstance(e.ctx, ast.Load):
        raise error_at(e, Code.INVALID_ASSIGNMENT, f"`{enum.name}.{e.attr}` is a member and cannot be changed")
    cx.members[e] = enum.members.index(e.attr)
    return enum.type()


def enum_attribute(cx: FnCtxt, e: ast.Attribute, base: EnumT) -> Type:
    made = lifted_property(cx, e, base)
    if made is not None:
        return made
    if e.attr not in ("name", "value"):
        raise error_at(e, Code.UNRESOLVED_ATTRIBUTE, f"an enum member has `name` and `value`, not `{e.attr}`")
    cx.enter.expr(cx, e.value, None, Mode.READ)
    return STR if e.attr == "name" else cx.enums[base.name].value_type()


def index_bounds(cx: FnCtxt, e: ast.Subscript, kind: str) -> None:
    if isinstance(e.slice, ast.Slice):
        filled_bounds(cx, e.slice)
    slice_bounds(cx, e.slice, kind)
    cx.fresh_subscripts.add(e)


def number_attribute(cx: FnCtxt, e: ast.Attribute, base: Type) -> Type | None:
    table = INT_METHODS if base == INT else FLOAT_METHODS
    if base not in (INT, FLOAT) or not isinstance(e.ctx, ast.Load) or f"${e.attr}" not in table:
        return None
    call = called_method(e.value, f"${e.attr}", [], e)
    return rewritten_call(cx, e, call)
