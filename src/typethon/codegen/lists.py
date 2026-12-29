import sys

from typethon.codegen.c_names import list_names, mangle
from typethon.codegen.comparisons import item_equal
from typethon.codegen.folds import EMPTY, less_than
from typethon.codegen.headers import instantiate
from typethon.codegen.keys import key_functions
from typethon.codegen.shown import raise_shown, repr_item
from typethon.codegen.sorting import order_by_functions
from typethon.codegen.text_parts import BYTES_LIST_DEFS, FILE_LIST_DEFS, STR_LIST_DEFS
from typethon.codegen.values import drop, duplicate, passed, zero
from typethon.middle.types import (
    BOOL,
    BYTES,
    FLOAT,
    INT,
    STR,
    ClassT,
    DynT,
    ListT,
    Type,
    VarTupleT,
    extreme_item,
    hashable,
    is_copy,
    printable,
    searchable,
    summed,
)


def not_among(t: ListT, ptr: str) -> str:
    if isinstance(t, VarTupleT):
        return 'tt_raise(TT_VALUE_ERROR, "tuple.index(x): x not in tuple", line);'
    if sys.version_info >= (3, 14):
        return 'tt_raise(TT_VALUE_ERROR, "list.index(x): x not in list", line);'
    return raise_shown("TT_VALUE_ERROR", f'{repr_item(t.elem, ptr)} tt_out_text(" is not in list");', "")


LIST_ENDS = {"open": "tt_out_char('[');", "close": "tt_out_char(']');"}
TUPLE_ENDS = {"open": "tt_out_char('(');", "close": 'tt_out_text(l->len == 1 ? ",)" : ")");'}


def list_values(t: ListT) -> dict[str, str]:
    m, ct, e = list_names(t)
    em, copied = mangle(t.elem), is_copy(t.elem)
    key, item = passed(t.elem, "v")
    if copied:
        copy_items = f"if (l->len) memcpy(r.data, l->data, sizeof({e}) * (size_t)l->len);"
    else:
        copy_items = f"for (int64_t i = 0; i < l->len; i++) r.data[i] = tt_copy_{em}(&l->data[i]);"
    return {
        "m": m,
        "ct": ct,
        "e": e,
        "em": em,
        "key": key,
        "item": item,
        "copy_items": copy_items,
        "drop_items": "" if copied else f"for (int64_t i = l->len; i-- > 0;) {drop(t.elem, '&l->data[i]')}",
        "drop_at": "" if copied else drop(t.elem, "&l->data[p]"),
        "item_copy": duplicate(t.elem, "l->data[i]"),
        "copy_from": duplicate(t.elem, "r->data[i]"),
        "drop_v": "" if copied else drop(t.elem, "&v"),
        "drop_x": "(void)x;" if copied else drop(t.elem, "&x"),
        "drop_default": "" if copied else drop(t.elem, "&dflt"),
        "best": "l->data[best]" if copied else f"tt_copy_{em}(&l->data[best])",
        "above": less_than(t.elem, "l->data[best]", "l->data[i]"),
        "below": less_than(t.elem, "l->data[i]", "l->data[best]"),
        "zero": zero(t.elem),
        "empty": EMPTY,
    }


def sums_of(t: Type) -> list[str]:
    return (["sum value"] if is_copy(t) else ["sum library"]) if summed(t) else []


def reduce_sections(t: ListT) -> list[str]:
    sections = {
        INT: ["sum int", "weights"],
        FLOAT: ["sum float", "weights"],
        BOOL: ["any all"],
    }.get(t.elem, sums_of(t.elem))
    return sections + (["extremes"] if extreme_item(t.elem) else [])


def list_functions(t: ListT, equal: frozenset[str] = frozenset(), lesser: frozenset[str] = frozenset()) -> list[str]:
    values = list_values(t)
    found = searchable(t.elem) or (isinstance(t.elem, ClassT | DynT) and t.elem.name in equal)
    sections = ["list", "random"] + (["search"] if found else []) + reduce_sections(t)
    if t.elem in (INT, FLOAT):
        sections.append("mixed")
        values |= {"other": "double", "cmp": "tt_cmp_if"} if t.elem == INT else {"other": "int64_t", "cmp": "tt_cmp_fi"}
    if found:
        values |= {"not_among": not_among(t, values["item"]), "same": item_equal(t.elem, equal)}
    if printable(t):
        sections.append("repr")
        values["repr_item"] = repr_item(t.elem, "&l->data[i]")
        values |= TUPLE_ENDS if isinstance(t, VarTupleT) else LIST_ENDS
    defs = [d for section in sections for d in instantiate("objects/list.h", section, values)]
    keys = key_functions(t) if isinstance(t, VarTupleT) and hashable(t) else []
    texts = {ListT(STR): [*STR_LIST_DEFS, *FILE_LIST_DEFS], ListT(BYTES): BYTES_LIST_DEFS}
    return defs + keys + order_by_functions(t, lesser) + texts.get(t, [])
