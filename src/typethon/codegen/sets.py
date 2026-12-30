import sys
from collections.abc import Container

from typethon.codegen.c_names import ctype, mangle
from typethon.codegen.comparisons import compare_head, item_equal
from typethon.codegen.headers import instantiate
from typethon.codegen.keys import key_functions, python_hash
from typethon.codegen.shown import repr_item
from typethon.codegen.values import drop, passed
from typethon.middle.intrinsic import Intrinsic
from typethon.middle.program import SET_CHAINS
from typethon.middle.types import STR, FrozenSetT, ListT, SetT, is_copy

REBUILT = sys.version_info < (3, 14)
SOURCES = {
    "set": ("", "", ""),
    "list": ("_L", "", ""),
    "dict": ("_D", ", const bool *gone, int64_t used", ", gone, used"),
}
SET_ENDS = {"empty": "set()", "open": "{", "close": "}"}


class SetNames:
    def __init__(self, t: SetT) -> None:
        self.m, self.ct, self.e, self.em = mangle(t), ctype(t), ctype(t.elem), mangle(t.elem)
        self.lt = ctype(ListT(t.elem))
        self.copied = is_copy(t.elem)

    def held(self) -> str:
        return f"tt_shas_{self.m}(s, k)"

    def own(self, ptr: str) -> str:
        return f"*{ptr}" if self.copied else f"tt_copy_{self.em}({ptr})"

    def toggled(self) -> str:
        return f"if (!tt_sdel_{self.m}(s, k)) tt_add_{self.m}(s, {self.own('k')});"

    def each(self, source: str, body: str) -> str:
        if source == "set":
            head = "TT_EACH_LIVE(o, j)"
            return f"{head} {{ {self.e} *k = &o->keys.data[j]; {body} }}"
        skip = "if (gone && gone[j]) continue; " if source == "dict" else ""
        return f"for (int64_t j = 0; j < o->len; j++) {{ {skip}{self.e} *k = &o->data[j]; {body} }}"


def shared_functions() -> list[str]:
    message = "pop from an empty set"
    return [
        f'static void tt_empty_pop(int line) {{ tt_str k = tt_str_view("{message}", {len(message)}); '
        "tt_key_error_str(&k, line); }"
    ]


def set_values(t: SetT, n: SetNames, equal: Container[str]) -> dict[str, str]:
    frozen = isinstance(t, FrozenSetT)
    karg, kptr = passed(t.elem, "k")
    drop_key = "" if n.copied else drop(t.elem, "&s->keys.data[j]")
    return {
        "m": n.m,
        "ct": n.ct,
        "e": n.e,
        "em": n.em,
        "same": item_equal(t.elem, equal),
        "lt": n.lt,
        "lm": mangle(ListT(t.elem)),
        "karg": karg,
        "kptr": kptr,
        "hash": python_hash(t.elem, "(*k)", "h"),
        "drop_new": "" if n.copied else drop(t.elem, "&k"),
        "drop_key": drop_key,
        "drop_live": "" if n.copied else f"if (s->live[j] == 1) {drop_key}",
        "own": n.own("k"),
        "copied": f"tt_clone_{n.m}(o)" if frozen else f"tt_merged_{n.m}(o)",
        "repr_key": repr_item(t.elem, "&s->keys.data[j]"),
        **({"empty": "frozenset()", "open": "frozenset({", "close": "})"} if frozen else SET_ENDS),
    }


def shared_bodies(n: SetNames) -> dict[str, str]:
    m, ct, own, found = n.m, n.ct, n.own("k"), n.held()
    return {
        "update": f"tt_merge_{m}(s, o);",
        "intersection": f"if (s == o) return tt_merged_{m}(s); {ct} *big = s; "
        f"if (o->used > s->used) {{ big = o; o = s; }} {ct} r = {{0}}; "
        f"{n.each('set', f'if (tt_shas_{m}(big, k)) tt_add_{m}(&r, {own});')} return r;",
        "difference_update": f"if (s == o) {{ tt_clear_{m}(s); return; }} {n.each('set', f'tt_sdel_{m}(s, k);')} "
        f"tt_sprune_{m}(s);",
        "difference": f"if ((s->used >> 2) > o->used) {{ {ct} r = tt_merged_{m}(s); "
        f"tt_difference_update_{m}(&r, o); return r; }} {ct} *a = s; s = o; o = a; {ct} r = {{0}}; "
        f"{n.each('set', f'if (!{found}) tt_add_{m}(&r, {own});')} return r;",
        "symmetric_difference_update": f"if (s == o) {{ tt_clear_{m}(s); return; }} {n.each('set', n.toggled())}",
        "symmetric_difference": f"{ct} r = tt_merged_{m}(o); tt_symmetric_difference_update_{m}(&r, s); return r;",
        "issubset": f"if (s->used > o->used) return false; {ct} *a = s; s = o; o = a; "
        f"{n.each('set', f'if (!{found}) return false;')} return true;",
        "issuperset": f"return tt_issubset_{m}(o, s);",
        "isdisjoint": f"if (o->used > s->used) {{ {ct} *a = s; s = o; o = a; }} "
        f"{n.each('set', f'if ({found}) return false;')} return true;",
    }


def listed_bodies(n: SetNames, source: str) -> dict[str, str]:
    m, ct, own, found = n.m, n.ct, n.own("k"), n.held()
    made = f"{ct} t = tt_sfrom_list_{m}(o);" if source == "list" else f"{ct} t = tt_poured_{m}(o, gone, used);"
    bodies = {
        "update": n.each(source, f"tt_add_{m}(s, {own});"),
        "intersection": f"{ct} r = {{0}}; {n.each(source, f'if ({found}) tt_add_{m}(&r, {own});')} return r;",
        "difference_update": f"{n.each(source, f'tt_sdel_{m}(s, k);')} tt_sprune_{m}(s);",
        "difference": f"{ct} r = tt_merged_{m}(s); tt_difference_update_{m}_L(&r, o); return r;",
        "symmetric_difference_update": f"{made} tt_symmetric_difference_update_{m}(s, &t); tt_drop_{m}(&t);",
        "symmetric_difference": f"{made} tt_symmetric_difference_update_{m}(&t, s); return t;",
        "issubset": f"{made} bool r = tt_issubset_{m}(s, &t); tt_drop_{m}(&t); return r;",
        "issuperset": f"{n.each(source, f'if (!{found}) return false;')} return true;",
        "isdisjoint": f"{n.each(source, f'if ({found}) return false;')} return true;",
    }
    if source == "dict":
        bodies["update"] = f"tt_pour_{m}(s, o, gone, used);"
        bodies["difference"] = f"{made} {ct} r = tt_difference_{m}(s, &t); tt_drop_{m}(&t); return r;"
        bodies["symmetric_difference_update"] = n.each(source, n.toggled())
    return bodies


def operation_functions(n: SetNames, source: str) -> list[str]:
    m, ct = n.m, n.ct
    sfx, more, rest = SOURCES[source]
    head = f"{ct} *s, {ct if source == 'set' else n.lt} *o{more}"
    bodies = shared_bodies(n) if source == "set" else listed_bodies(n, source)
    alias = "if ((void *)s != (void *)o) " if source == "set" else ""
    bodies["union"] = f"{ct} r = tt_merged_{m}(s); {alias}tt_update_{m}{sfx}(&r, o{rest}); return r;"
    bodies["intersection_update"] = f"tt_sreplace_{m}(s, tt_intersection_{m}{sfx}(s, o{rest}));"
    results = {"union": ct, "intersection": ct, "difference": ct, "symmetric_difference": ct}
    results |= {"issubset": "bool", "issuperset": "bool", "isdisjoint": "bool"}
    chains = [
        f"static {ct} tt_{op.value}_more_{m}{sfx}({ct} r, {head}) {{ "
        f"{alias if op is Intrinsic.UNION else ''}tt_{update.value}_{m}{sfx}(&r, o{rest}); return r; }}"
        for op, update in SET_CHAINS.items()
    ]
    defs = [f"static {results.get(name, 'void')} tt_{name}_{m}{sfx}({head}) {{ {b} }}" for name, b in bodies.items()]
    return defs + chains


def set_functions(t: SetT, equal: Container[str] = ()) -> list[str]:
    n = SetNames(t)
    values = set_values(t, n, equal)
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
        *instantiate("objects/set.h", "table", values),
        *instantiate("objects/set.h", "frozen rebuilt" if REBUILT else "frozen", values),
        *operation_functions(n, "set"),
        *operation_functions(n, "list"),
        *operation_functions(n, "dict"),
        *(instantiate("objects/set.h", "listed", values) if isinstance(t, FrozenSetT) else []),
        *instantiate("objects/set.h", "key views", values),
        order,
        *(text if t.elem == STR else []),
        *(key_functions(t) if isinstance(t, FrozenSetT) else []),
    ]
