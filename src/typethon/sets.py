import sys

from typethon.c_types import compare_head, ctype, drop, mangle, passed, python_hash, repr_item, sorted_function
from typethon.conversions import REDUCIBLE
from typethon.headers import instantiate
from typethon.program import SET_CHAINS, Intrinsic
from typethon.types import STR, ListT, SetT, is_copy

REBUILT = sys.version_info < (3, 14)


class SetNames:
    def __init__(self, t: SetT) -> None:
        self.m, self.ct, self.e, self.em = mangle(t), ctype(t), ctype(t.elem), mangle(t.elem)
        self.lt = ctype(ListT(t.elem))
        self.copied = is_copy(t.elem)

    def own(self, ptr: str) -> str:
        return f"*{ptr}" if self.copied else f"tt_copy_{self.em}({ptr})"

    def each(self, source: str, body: str) -> str:
        if source == "set":
            head = "TT_EACH_LIVE(o, j)"
            return f"{head} {{ {self.e} *k = &o->keys.data[j]; {body} }}"
        return f"for (int64_t j = 0; j < o->len; j++) {{ {self.e} *k = &o->data[j]; {body} }}"


def shared_functions() -> list[str]:
    message = "pop from an empty set"
    return [
        f'static void tt_empty_pop(int line) {{ tt_str k = tt_str_view("{message}", {len(message)}); '
        "tt_key_error_str(&k, line); }"
    ]


def table_functions(t: SetT, n: SetNames) -> list[str]:
    karg, kptr = passed(t.elem, "k")
    drop_key = "" if n.copied else drop(t.elem, "&s->keys.data[j]")
    values = {
        "m": n.m,
        "ct": n.ct,
        "e": n.e,
        "em": n.em,
        "lt": n.lt,
        "lm": mangle(ListT(t.elem)),
        "karg": karg,
        "kptr": kptr,
        "hash": python_hash(t.elem, "(*k)", "h"),
        "drop_new": "" if n.copied else drop(t.elem, "&k"),
        "drop_key": drop_key,
        "drop_live": "" if n.copied else f"if (s->live[j] == 1) {drop_key}",
        "own": n.own("k"),
        "repr_key": repr_item(t.elem, "&s->keys.data[j]"),
    }
    sections = ["table", "frozen rebuilt" if REBUILT else "frozen"]
    return [d for section in sections for d in instantiate("set.h", section, values)]


def operation_functions(n: SetNames, source: str) -> list[str]:
    m, ct = n.m, n.ct
    sfx, ot = ("", ct) if source == "set" else ("_L", n.lt)
    head = f"{ct} *s, {ot} *o"
    found = f"tt_shas_{m}(s, k)"
    own = n.own("k")
    if source == "set":
        bodies = {
            "update": f"tt_merge_{m}(s, o);",
            "intersection": f"if (s == o) return tt_copy_{m}(s); {ct} *big = s; "
            f"if (o->used > s->used) {{ big = o; o = s; }} {ct} r = {{0}}; "
            f"{n.each('set', f'if (tt_shas_{m}(big, k)) tt_add_{m}(&r, {own});')} return r;",
            "difference_update": f"if (s == o) {{ tt_clear_{m}(s); return; }} {n.each('set', f'tt_sdel_{m}(s, k);')} "
            f"tt_sprune_{m}(s);",
            "difference": f"if ((s->used >> 2) > o->used) {{ {ct} r = tt_copy_{m}(s); "
            f"tt_difference_update_{m}(&r, o); return r; }} {ct} *a = s; s = o; o = a; {ct} r = {{0}}; "
            f"{n.each('set', f'if (!{found}) tt_add_{m}(&r, {own});')} return r;",
            "symmetric_difference_update": f"if (s == o) {{ tt_clear_{m}(s); return; }} "
            f"{n.each('set', f'if (!tt_sdel_{m}(s, k)) tt_add_{m}(s, {own});')}",
            "symmetric_difference": f"{ct} r = tt_copy_{m}(o); tt_symmetric_difference_update_{m}(&r, s); return r;",
            "issubset": f"if (s->used > o->used) return false; {ct} *a = s; s = o; o = a; "
            f"{n.each('set', f'if (!{found}) return false;')} return true;",
            "issuperset": f"return tt_issubset_{m}(o, s);",
            "isdisjoint": f"if (o->used > s->used) {{ {ct} *a = s; s = o; o = a; }} "
            f"{n.each('set', f'if ({found}) return false;')} return true;",
        }
    else:
        bodies = {
            "update": n.each("list", f"tt_add_{m}(s, {own});"),
            "intersection": f"{ct} r = {{0}}; {n.each('list', f'if ({found}) tt_add_{m}(&r, {own});')} return r;",
            "difference_update": f"{n.each('list', f'tt_sdel_{m}(s, k);')} tt_sprune_{m}(s);",
            "difference": f"{ct} r = tt_copy_{m}(s); tt_difference_update_{m}_L(&r, o); return r;",
            "symmetric_difference_update": f"{ct} t = tt_sfrom_list_{m}(o); tt_symmetric_difference_update_{m}(s, &t); "
            f"tt_drop_{m}(&t);",
            "symmetric_difference": f"{ct} r = tt_sfrom_list_{m}(o); "
            f"tt_symmetric_difference_update_{m}(&r, s); return r;",
            "issubset": f"{ct} t = tt_sfrom_list_{m}(o); bool r = tt_issubset_{m}(s, &t); tt_drop_{m}(&t); return r;",
            "issuperset": f"{n.each('list', f'if (!{found}) return false;')} return true;",
            "isdisjoint": f"{n.each('list', f'if ({found}) return false;')} return true;",
        }
    alias = "if ((void *)s != (void *)o) " if source == "set" else ""
    bodies["union"] = f"{ct} r = tt_copy_{m}(s); {alias}tt_update_{m}{sfx}(&r, o); return r;"
    bodies["intersection_update"] = f"tt_sreplace_{m}(s, tt_intersection_{m}{sfx}(s, o));"
    results = {"union": ct, "intersection": ct, "difference": ct, "symmetric_difference": ct}
    results |= {"issubset": "bool", "issuperset": "bool", "isdisjoint": "bool"}
    chains = [
        f"static {ct} tt_{op.value}_more_{m}{sfx}({ct} r, {head}) {{ "
        f"{alias if op is Intrinsic.UNION else ''}tt_{update.value}_{m}{sfx}(&r, o); return r; }}"
        for op, update in SET_CHAINS.items()
    ]
    defs = [f"static {results.get(name, 'void')} tt_{name}_{m}{sfx}({head}) {{ {b} }}" for name, b in bodies.items()]
    return defs + chains


def listed_functions(t: SetT, n: SetNames) -> list[str]:
    m, ct, e, lt, lk = n.m, n.ct, n.e, n.lt, mangle(ListT(t.elem))
    items = f"{lt} l = tt_items_{m}(s);"
    signatures = {
        "min": (e, ", int line", "line"),
        "max": (e, ", int line", "line"),
        "min_or": (e, f", {e} dflt", "dflt"),
        "max_or": (e, f", {e} dflt", "dflt"),
        "sum": ("int64_t", ", int64_t start, int line", "start, line"),
        "any": ("bool", "", ""),
        "all": ("bool", "", ""),
    }
    defs = [
        f"static {lt} tt_items_{m}({ct} *s) {{ {lt} l = tt_new_{lk}(s->used); "
        "TT_EACH_LIVE(s, j) "
        f"tt_push_{lk}(&l, {n.own('&s->keys.data[j]')}); return l; }}",
        sorted_function(m, ct, ListT(t.elem), f"tt_items_{m}(c)"),
    ]
    for name in (name for name in signatures if t.elem in REDUCIBLE[name.removesuffix("_or")]):
        ret, params, args = signatures[name]
        call = f"tt_{name}_{lk}(&l{', ' if args else ''}{args})"
        defs.append(
            f"static {ret} tt_{name}_{m}({ct} *s{params}) {{ {items} {ret} r = {call}; tt_drop_{lk}(&l); return r; }}"
        )
    return defs


def set_functions(t: SetT) -> list[str]:
    n = SetNames(t)
    m = n.m
    order = (
        f"{compare_head(t)} {{ return op == TT_LT ? a->used < b->used && "
        f"tt_issubset_{m}(a, b) : op == TT_LE ? tt_issubset_{m}(a, b) : op == TT_GT ? b->used < a->used && "
        f"tt_issubset_{m}(b, a) : tt_issubset_{m}(b, a); }}"
    )
    text = [
        f"static {n.ct} tt_sfrom_text_{m}(tt_str *o) {{ {n.ct} s = {{0}}; int64_t i = 0; "
        f"while (i < o->len) tt_add_{m}(&s, tt_str_next(o, &i)); return s; }}"
    ]
    return [
        *table_functions(t, n),
        *listed_functions(t, n),
        *operation_functions(n, "set"),
        *operation_functions(n, "list"),
        order,
        *(text if t.elem == STR else []),
    ]
