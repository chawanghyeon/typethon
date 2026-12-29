from collections.abc import Callable

from typethon.codegen.c_names import ctype, mangle
from typethon.codegen.keys import key_functions
from typethon.codegen.shown import repr_item, str_item
from typethon.codegen.structs import in_box
from typethon.codegen.values import drop, duplicate, held_as, owner_functions, passed, variants, zero
from typethon.middle.conversions import conversion
from typethon.middle.intrinsic import Intrinsic
from typethon.middle.library import CText, DerivedCall
from typethon.middle.types import (
    BYTES,
    CHANGED_KIND,
    INT,
    NUMBER,
    OPENED,
    REBASED,
    STR,
    WIDENED,
    OpaqueT,
    TupleT,
    Type,
    UnionT,
    VarTupleT,
    hashable,
    is_copy,
    present,
    printable,
)


def union_functions(t: UnionT, boxes: set[str]) -> list[str]:
    m, ct = mangle(t), ctype(t)
    owned = [i for i, e in enumerate(t.members) if not is_copy(e)]
    inside = [i for i, e in enumerate(t.members) if in_box(e, boxes)]
    defs = [made_of(t, i, i in inside) for i in range(len(t.members))]
    for i in inside:
        taken = f"static {ctype(t.members[i])} tt_take{i}_{m}({ct} *p)"
        defs.append(f"{taken} {{ {ctype(t.members[i])} v = *p->m{i}; tt_free(p->m{i}); return v; }}")
    if owned:

        def dropped(e: Type, name: str) -> str:
            gone = drop(e, f"&p->{name}")
            box = f"p->{name.removesuffix('[0]')}"
            return f"if ({box}) {{ {gone} tt_free({box}); }}" if in_box(e, boxes) else gone

        def copied(e: Type, name: str) -> str:
            made = f"tt_copy_{mangle(e)}(&p->{name})"
            return f"r = {held_as(t, e, made)};"

        drops = variants(t, dropped, "p->tag", owned)
        copies = variants(t, copied, "p->tag", owned)
        defs += owner_functions(t, drops, copies)
    if printable(t):
        defs += [
            f"static void tt_{name}_{m}({ct} *p) {{ {each_variant(t, item)} }}"
            for name, item in (("print", str_item), ("repr", repr_item))
        ]
    return defs + (key_functions(t) if hashable(t) else [])


def made_of(t: UnionT, i: int, boxed: bool) -> str:
    ct, member = ctype(t), ctype(t.members[i])
    held = f"{member} *b = tt_alloc(sizeof({member})); *b = v; " if boxed else ""
    field = f".m{i} = {'b' if boxed else '{v}'}"
    return f"static {ct} tt_as{i}_{mangle(t)}({member} v) {{ {held}return ({ct}){{{i}, {field}}}; }}"


def each_variant(t: UnionT, item: Callable[[Type, str], str]) -> str:
    return variants(t, lambda e, name: item(e, f"&p->{name}"), "p->tag")


def raised_change(t: Type) -> str:
    return f'tt_raise(TT_RUNTIME_ERROR, "{CHANGED_KIND}", line); return {zero(t)};'


def number_held(name: str, source: Type, target: Type) -> str:
    assert isinstance(source, UnionT)
    param, value = passed(source, "v")

    def read(member: Type, field: str) -> str:
        found = conversion(Intrinsic.INT if target == INT else Intrinsic.FLOAT, member)
        if found is None or not isinstance(found.c, str):
            return raised_change(target)
        given = f"&u->{field}" if member in (STR, BYTES) else f"u->{field}"
        return f"return {found.c.format(given, line='line')};"

    head = f"static {ctype(target)} {name}({param}, int line)"
    return f"{head} {{ (void)line; {ctype(source)} *u = {value}; {variants(source, read, 'u->tag')} }}"


def widened(name: str, source: Type, target: Type) -> str:
    held, taken = present(source), present(target)
    assert held is not None and taken is not None
    members = taken.members if isinstance(taken, UnionT) else (taken,)
    param, value = passed(source, "v")

    def kept(member: Type, place: str) -> str:
        if member not in members:
            return raised_change(target)
        made = duplicate(member, place)
        if isinstance(taken, UnionT) and taken != member:
            made = held_as(taken, member, made)
        return f"return {made if taken == target else f'tt_some_{mangle(target)}({made})'};"

    absent, inner = "", "p"
    if held != source:
        nothing = f"return {zero(target)};" if taken != target else raised_change(target)
        absent, inner = f"if (!p->has) {{ {nothing} }} ", f"tt_val_{mangle(source)}(p)"
    head = f"static {ctype(target)} {name}({param}, int line)"
    start = f"{ctype(source)} *p = {value}; {absent}{ctype(held)} *u = {inner};"
    rest = kept(held, "(*u)")
    if isinstance(held, UnionT):
        rest = variants(held, lambda member, name: kept(member, f"u->{name}"), "u->tag")
    return f"{head} {{ (void)line; {start} {rest} }}"


def rebased(name: str, source: Type, target: Type) -> str:
    held, base = present(source), present(target)
    assert isinstance(held, OpaqueT) and base is not None
    param, value = passed(source, "v")
    absent = "" if held == source else f"if (!p->has) return {zero(target)}; "
    inner = "p" if held == source else f"tt_val_{mangle(source)}(p)"
    made = held.rules.bases[base].format(f"(*{inner})")
    made = made if base == target else f"tt_some_{mangle(target)}({made})"
    head = f"static {ctype(target)} {name}({param}, int line)"
    return f"{head} {{ (void)line; {ctype(source)} *p = {value}; {absent}return {made}; }}"


def opened(name: str, source: Type, target: Type) -> str:
    held = present(target)
    assert isinstance(source, TupleT) and isinstance(held, VarTupleT)
    (param, value), m = passed(source, "v"), mangle(held)
    items = " ".join(f"tt_push_{m}(&r, {duplicate(t, f'p->f{i}')});" for i, t in enumerate(source.elems))
    made = "r" if held == target else f"tt_some_{mangle(target)}(r)"
    start = f"{ctype(source)} *p = {value}; {ctype(held)} r = tt_new_{m}({len(source.elems)});"
    return f"static {ctype(target)} {name}({param}, int line) {{ (void)line; {start} {items} return {made}; }}"


def converted(write: Callable[[str, Type, Type], str], kind: str, call: DerivedCall) -> CText:
    (source,) = call.types
    name = f"tt_{kind}_{mangle(source)}_to_{mangle(call.result)}"
    return CText(f"{name}({call.args[0]}, {call.line})", (write(name, source, call.result),))


def held_number(call: DerivedCall) -> CText:
    return converted(number_held, "number", call)


def widening(call: DerivedCall) -> CText:
    return converted(widened, "widened", call)


def rebasing(call: DerivedCall) -> CText:
    return converted(rebased, "rebased", call)


def opening(call: DerivedCall) -> CText:
    return converted(opened, "opened", call)


CONVERSIONS = {NUMBER: held_number, WIDENED: widening, REBASED: rebasing, OPENED: opening}
