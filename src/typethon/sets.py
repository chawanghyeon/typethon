import sys

from typethon.c_types import compare_head, ctype, drop, mangle, python_hash, repr_item
from typethon.program import SET_CHAINS, Intrinsic
from typethon.types import BOOL, INT, STR, ListT, SetT, Type, is_copy

REBUILT = sys.version_info < (3, 14)
REDUCERS: dict[Type, tuple[str, ...]] = {INT: ("min", "max", "sum"), STR: ("min", "max"), BOOL: ("any", "all")}


class SetNames:
    def __init__(self, t: SetT) -> None:
        self.m, self.ct, self.e, self.em = mangle(t), ctype(t), ctype(t.elem), mangle(t.elem)
        self.lt = ctype(ListT(t.elem))
        self.copied = is_copy(t.elem)

    def own(self, ptr: str) -> str:
        return f"*{ptr}" if self.copied else f"tt_copy_{self.em}({ptr})"

    def each(self, source: str, body: str) -> str:
        if source == "set":
            head = "for (int64_t j = 0; j < o->keys.len; j++) if (o->live[j] == 1)"
            return f"{head} {{ {self.e} *k = &o->keys.data[j]; {body} }}"
        return f"for (int64_t j = 0; j < o->len; j++) {{ {self.e} *k = &o->data[j]; {body} }}"


def shared_functions() -> list[str]:
    message = "pop from an empty set"
    return [
        "static void tt_empty_pop(int line) { if (tt_unwinding) return; "
        f"tt_raise_key(TT_STR_KEY, 0, (tt_str){{(char *)\"'{message}'\", {len(message) + 2}}}, line); "
        f'tt_keep(&tt_raised.key_str, (tt_str){{(char *)"{message}", {len(message)}}}, line); }}'
    ]


def table_functions(t: SetT, n: SetNames) -> list[str]:
    m, ct, e, em = n.m, n.ct, n.e, n.em
    karg, kptr = (f"{e} k", "&k") if n.copied else (f"{e} *k", "k")
    drop_key = "" if n.copied else drop(t.elem, "&s->keys.data[j]")
    drop_new = "" if n.copied else drop(t.elem, "&k")
    alloc = "tt_alloc((size_t)tt_size(0, n, {}, 0))"
    grow = f"tt_sresize_{m}(s, s->used > 50000 ? s->used * 2 : s->used * 4);"
    own = n.own("k")
    return [
        f"static int64_t tt_shash_{m}({e} *k) {{ int64_t h; {python_hash(t.elem, '(*k)', 'h')} return h; }}",
        f"static bool tt_sprobe_{m}({ct} *s, {e} *k, int64_t h, int64_t *slot) {{ "
        "uint64_t mask = (uint64_t)s->keys.len - 1, perturb = (uint64_t)h, i = (uint64_t)h & mask; int64_t free = -1; "
        "for (;;) { uint64_t last = i + 9 <= mask ? i + 9 : i; for (uint64_t j = i; j <= last; j++) { "
        "if (!s->live[j]) { *slot = free >= 0 ? free : (int64_t)j; return false; } "
        "if (s->live[j] == 2) free = (int64_t)j; "
        f"else if (s->hashes[j] == h && tt_eq_{em}(&s->keys.data[j], k)) {{ *slot = (int64_t)j; return true; }} }} "
        "perturb >>= 5; i = (i * 5 + 1 + perturb) & mask; } }",
        f"static int64_t tt_nth_{m}({ct} *s, int64_t i) {{ int64_t j = 0; "
        "for (;; j++) if (s->live[j] == 1 && i-- == 0) return j; }",
        f"static void tt_sput_{m}({ct} *s, int64_t j, {e} k, int64_t h) {{ "
        "s->keys.data[j] = k; s->hashes[j] = h; s->live[j] = 1; }",
        f"static void tt_stable_{m}({ct} *s, int64_t n) {{ s->keys = tt_new_{mangle(ListT(t.elem))}(n); "
        f"s->keys.len = n; s->hashes = {alloc.format('sizeof(int64_t)')}; s->live = {alloc.format('1')}; "
        "memset(s->live, 0, (size_t)n); }",
        f"static void tt_sresize_{m}({ct} *s, int64_t minused) {{ int64_t n = 8; while (n <= minused) n *= 2; "
        "if (n == 8 && s->keys.len == 8 && s->fill == s->used) return; "
        f"{ct} o = *s; tt_stable_{m}(s, n); s->fill = s->used; "
        "for (int64_t j = 0; j < o.keys.len; j++) if (o.live[j] == 1) { int64_t at; "
        f"tt_sprobe_{m}(s, &o.keys.data[j], o.hashes[j], &at); tt_sput_{m}(s, at, o.keys.data[j], o.hashes[j]); }} "
        "tt_free(o.keys.data); tt_free(o.hashes); tt_free(o.live); }",
        f"static void tt_add_{m}({ct} *s, {e} k) {{ if (!s->keys.len) tt_sresize_{m}(s, 0); "
        f"int64_t h = tt_shash_{m}(&k), j; if (tt_sprobe_{m}(s, &k, h, &j)) {{ {drop_new} "
        f"return; }} bool unused = !s->live[j]; tt_sput_{m}(s, j, k, h); s->used++; "
        f"if (unused && ++s->fill * 5 >= (s->keys.len - 1) * 3) {grow} }}",
        f"static bool tt_shas_{m}({ct} *s, {e} *k) {{ int64_t j; "
        f"return s->keys.len && tt_sprobe_{m}(s, k, tt_shash_{m}(k), &j); }}",
        f"static bool tt_has_{m}({ct} *s, {karg}) {{ return tt_shas_{m}(s, {kptr}); }}",
        f"static bool tt_sdel_{m}({ct} *s, {e} *k) {{ int64_t j; "
        f"if (!s->keys.len || !tt_sprobe_{m}(s, k, tt_shash_{m}(k), &j)) return false; "
        f"{drop_key} s->live[j] = 2; s->used--; return true; }}",
        f"static void tt_discard_{m}({ct} *s, {karg}) {{ tt_sdel_{m}(s, {kptr}); }}",
        f"static void tt_remove_{m}({ct} *s, {karg}, int line) {{ "
        f"if (!tt_sdel_{m}(s, {kptr})) tt_key_error_{em}(k, line); }}",
        f"static {e} tt_pop_{m}({ct} *s, int line) {{ if (!s->used) {{ "
        "tt_empty_pop(line); "
        f"return ({e}){{0}}; }} "
        "uint64_t mask = (uint64_t)s->keys.len - 1, j = (uint64_t)s->finger & mask; "
        "while (s->live[j] != 1) j = (j + 1) & mask; "
        "s->live[j] = 2; s->used--; s->finger = (int64_t)j + 1; return s->keys.data[j]; }",
        f"static void tt_drop_{m}({ct} *s) {{ for (int64_t j = 0; j < s->keys.len; j++) {{ "
        f"{'' if n.copied else f'if (s->live[j] == 1) {drop_key}'} }} "
        "tt_free(s->keys.data); tt_free(s->hashes); tt_free(s->live); }",
        f"static void tt_sreplace_{m}({ct} *s, {ct} r) {{ int64_t finger = s->finger; tt_drop_{m}(s); "
        "*s = r; s->finger = finger; }",
        f"static void tt_clear_{m}({ct} *s) {{ tt_sreplace_{m}(s, ({ct}){{0}}); }}",
        f"static void tt_merge_{m}({ct} *s, {ct} *o) {{ if (s == o || !o->used) return; "
        f"if (!s->keys.len) tt_sresize_{m}(s, 0); "
        f"if ((s->fill + o->used) * 5 >= (s->keys.len - 1) * 3) tt_sresize_{m}(s, (s->used + o->used) * 2); "
        f"if (s->fill) {{ {n.each('set', f'tt_add_{m}(s, {own});')} return; }} "
        "bool same = s->keys.len == o->keys.len && o->fill == o->used; "
        + n.each(
            "set",
            f"{e} v = {n.own('k')}; int64_t at = j; "
            f"if (!same) tt_sprobe_{m}(s, &v, o->hashes[j], &at); tt_sput_{m}(s, at, v, o->hashes[j]);",
        )
        + " s->fill = s->used = o->used; }",
        f"static {ct} tt_copy_{m}({ct} *o) {{ {ct} s = {{0}}; tt_merge_{m}(&s, o); return s; }}",
        f"static {ct} tt_sfrom_list_{m}({n.lt} *o) {{ {ct} s = {{0}}; {n.each('list', f'tt_add_{m}(&s, {own});')} "
        "return s; }",
        f"static {ct} tt_frozen_{m}({ct} *o) {{ "
        + (
            f"{ct} r = {{0}}; {n.each('set', f'tt_add_{m}(&r, {own});')} "
            f"{ct} s = tt_copy_{m}(&r); tt_drop_{m}(&r); return s; }}"
            if REBUILT
            else f"return tt_copy_{m}(o); }}"
        ),
        f'static void tt_repr_{m}({ct} *s) {{ if (!s->used) {{ tt_out_text("set()"); return; }} '
        "tt_out_char('{'); bool first = true; for (int64_t j = 0; j < s->keys.len; j++) if (s->live[j] == 1) { "
        f'if (!first) tt_out_text(", "); first = false; {repr_item(t.elem, "&s->keys.data[j]")} }} '
        "tt_out_char('}'); }",
        f"static void tt_sprune_{m}({ct} *s) {{ if (s->fill - s->used > (s->keys.len - 1) / 4) {grow} }}",
    ]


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
        "sum": ("int64_t", ", int64_t start, int line", "start, line"),
        "any": ("bool", "", ""),
        "all": ("bool", "", ""),
    }
    defs = [
        f"static {lt} tt_items_{m}({ct} *s) {{ {lt} l = tt_new_{lk}(s->used); "
        f"for (int64_t j = 0; j < s->keys.len; j++) if (s->live[j] == 1) "
        f"tt_push_{lk}(&l, {n.own('&s->keys.data[j]')}); return l; }}",
        f"static {lt} tt_sorted_{m}({ct} *s, bool desc, int line) {{ {items} "
        f"tt_sort_{lk}(&l, desc, line); return l; }}",
    ]
    for name in REDUCERS.get(t.elem, ()):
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
