from collections.abc import Container

from typethon.codegen.c_names import ctype, mangle
from typethon.codegen.comparisons import item_equal
from typethon.codegen.shown import repr_item
from typethon.codegen.values import drop, duplicate, live_entry, passed, zero
from typethon.middle.types import DictT, ListT, OptT, TupleT, Type, dict_fields, immutable, is_copy, or_none, printable

EMPTY_POPITEM = "popitem(): dictionary is empty"
EMPTY = -1
DELETED = -2


class DictNames:
    def __init__(self, t: DictT) -> None:
        self.m, self.ct, self.k, self.v = mangle(t), ctype(t), ctype(t.key), ctype(t.value)
        self.km, self.lk, self.lv = mangle(t.key), mangle(ListT(t.key)), mangle(ListT(t.value))
        self.lb = mangle(dict_fields(t)["gone"])
        self.drop_default = "" if is_copy(t.value) else drop(t.value, "&dflt")
        self.drop_key = "" if is_copy(t.key) else drop(t.key, "&k")
        self.drop_value = "" if is_copy(t.value) else drop(t.value, "&v")


def index_functions(t: DictT, equal: Container[str]) -> list[str]:
    n = DictNames(t)
    m, ct, k, km, lk, lv, lb = n.m, n.ct, n.k, n.km, n.lk, n.lv, n.lb
    return [
        f"static void tt_slot_{m}({ct} *d, int64_t e) {{ uint64_t mask = (uint64_t)d->nslots - 1; "
        f"uint64_t h = tt_hash_{km}(&d->keys.data[e]) & mask; while (d->slots[h] >= 0) h = (h + 1) & mask; "
        f"d->slots[h] = e; }}",
        f"static void tt_compact_{m}({ct} *d) {{ if (!d->gone.len) return; int64_t w = 0; "
        f"for (int64_t e = 0; e < d->keys.len; e++) if (!d->gone.data[e]) {{ d->keys.data[w] = d->keys.data[e]; "
        f"d->vals.data[w] = d->vals.data[e]; w++; }} d->keys.len = d->vals.len = w; "
        f"tt_drop_{lb}(&d->gone); d->gone = (tt_{lb}){{0}}; }}",
        f"static bool tt_reindex_{m}({ct} *d, int64_t more) {{ int64_t n = tt_grown(0, (d->used + more) * 3, 8); "
        f"int64_t *slots = tt_new_slots(n); if (!slots) return false; tt_compact_{m}(d); "
        "tt_free(d->slots); d->slots = slots; d->nslots = n; d->spent = 0; "
        f"for (int64_t e = 0; e < d->keys.len; e++) tt_slot_{m}(d, e); return true; }}",
        f"static int64_t tt_probe_{m}({ct} *d, {k} *k) {{ if (!d->nslots) return -1; "
        f"uint64_t mask = (uint64_t)d->nslots - 1; for (uint64_t h = tt_hash_{km}(k) & mask;; h = (h + 1) & mask) "
        f"{{ int64_t e = d->slots[h]; if (e == {EMPTY}) return -1; "
        f"if (e >= 0 && {item_equal(t.key, equal)}(&d->keys.data[e], k)) return (int64_t)h; }} }}",
        f"static int64_t tt_find_{m}({ct} *d, {k} *k) {{ int64_t h = tt_probe_{m}(d, k); "
        "return h < 0 ? -1 : d->slots[h]; }",
        f"static bool tt_widen_{m}({ct} *d) {{ int64_t n = d->keys.len + 1; "
        f"if (n > d->keys.cap && !tt_reserve_{lk}(&d->keys, n)) return false; "
        f"if (n > d->vals.cap && !tt_reserve_{lv}(&d->vals, n)) return false; "
        f"if (d->gone.len && n > d->gone.cap && !tt_reserve_{lb}(&d->gone, n)) return false; "
        f"return (n + d->spent) * 2 + 2 <= d->nslots || tt_reindex_{m}(d, 1); }}",
        f"static bool tt_append_{m}({ct} *d, {k} k, {ctype(t.value)} v) {{ "
        f"if (!tt_widen_{m}(d)) {{ {n.drop_key} return false; }} tt_hold_{lk}(&d->keys, k); "
        f"tt_hold_{lv}(&d->vals, v); if (d->gone.len) tt_hold_{lb}(&d->gone, false); d->used++; "
        f"tt_slot_{m}(d, d->keys.len - 1); return true; }}",
    ]


def key_copy(t: DictT, km: str) -> str:
    return "k" if is_copy(t.key) else f"tt_copy_{km}(k)"


def dropped_key(t: DictT) -> str:
    return "" if is_copy(t.key) else drop(t.key, "&d->keys.data[e]")


def dropped_value(t: DictT) -> str:
    return "" if is_copy(t.value) else drop(t.value, "&d->vals.data[e]")


def setters(t: DictT) -> list[str]:
    n = DictNames(t)
    m, ct, v, km = n.m, n.ct, n.v, n.km
    karg, kptr = passed(t.key, "k")
    owned_key = key_copy(t, km)
    replaced = dropped_value(t)
    return [
        f"static void tt_{name}_{m}({ct} *d, {karg}, {v} v) {{ int64_t e = tt_find_{m}(d, {kptr}); "
        f"if (e >= 0) {{ {dropped} d->vals.data[e] = v; return; }} "
        f"if (!tt_append_{m}(d, {owned_key}, v)) {{ {refused} }} }}"
        for name, dropped, refused in (("set", replaced, n.drop_value), ("set_lent", "", ""))
    ]


def entry_functions(t: DictT) -> list[str]:
    n = DictNames(t)
    m, ct, k, v, km, lb = n.m, n.ct, n.k, n.v, n.km, n.lb
    karg, kptr = passed(t.key, "k")
    live = live_entry("&o->gone", "e")
    owned_key = key_copy(t, km)
    drop_value = dropped_value(t)
    drop_key = dropped_key(t)
    opt, pair = ctype(or_none(t.value)), ctype(TupleT((t.key, t.value)))
    pairs = ctype(ListT(TupleT((t.key, t.value))))
    lp, live_last = mangle(ListT(TupleT((t.key, t.value)))), live_entry("&d->gone", "e")
    return [
        f"static void tt_put_{m}({ct} *d, {k} k, {v} v) {{ int64_t e = tt_find_{m}(d, &k); "
        f"if (e >= 0) {{ {n.drop_key} {drop_value} d->vals.data[e] = v; return; }} "
        f"if (!tt_append_{m}(d, k, v)) {{ {n.drop_value} }} }}",
        *setters(t),
        f"static int64_t tt_enter_{m}({ct} *d, {karg}, {v} v) {{ int64_t e = tt_find_{m}(d, {kptr}); "
        f"if (e < 0 && tt_append_{m}(d, {owned_key}, v)) return d->keys.len - 1; {n.drop_value} return e; }}",
        f"static int64_t tt_index_{m}({ct} *d, {karg}, int line) {{ int64_t e = tt_find_{m}(d, {kptr}); "
        f"if (e < 0) tt_key_error_{km}(k, line); return e; }}",
        f"static void tt_clear_{m}({ct} *d) {{ tt_drop_{m}(d); *d = ({ct}){{0}}; }}",
        f"static void tt_extend_{m}({ct} *d, {ct} *o) {{ for (int64_t e = 0; e < o->keys.len; e++) if ({live}) "
        f"tt_put_{m}(d, {duplicate(t.key, 'o->keys.data[e]')}, {duplicate(t.value, 'o->vals.data[e]')}); }}",
        f"static void tt_absorb_{m}({ct} *d, {ct} o) {{ tt_compact_{m}(&o); "
        f"for (int64_t e = 0; e < o.keys.len; e++) tt_put_{m}(d, o.keys.data[e], o.vals.data[e]); "
        "tt_free(o.keys.data); tt_free(o.vals.data); tt_free(o.gone.data); tt_free(o.slots); }",
        f"static {ct} tt_union_{m}({ct} *a, {ct} *b) {{ {ct} r = tt_copy_{m}(a); tt_extend_{m}(&r, b); return r; }}",
        f"static {ct} tt_merge_{m}({ct} a, {ct} b) {{ tt_absorb_{m}(&a, b); return a; }}",
        f"static void tt_extend_pairs_{m}({ct} *d, {pairs} *o) {{ for (int64_t i = 0; i < o->len; i++) "
        f"tt_put_{m}(d, {duplicate(t.key, 'o->data[i].f0')}, {duplicate(t.value, 'o->data[i].f1')}); }}",
        f"static void tt_absorb_pairs_{m}({ct} *d, {pairs} o) {{ for (int64_t i = 0; i < o.len; i++) "
        f"tt_put_{m}(d, o.data[i].f0, o.data[i].f1); tt_free(tt_block_{lp}(&o)); }}",
        f"static {pairs} tt_entries_{m}({ct} *o) {{ {pairs} r = tt_new_{lp}(o->used); "
        f"for (int64_t e = 0; e < o->keys.len; e++) if ({live}) "
        f"tt_hold_{lp}(&r, ({pair}){{o->keys.data[e], o->vals.data[e]}}); return r; }}",
        f"static bool tt_has_{m}({ct} *d, {karg}) {{ return tt_find_{m}(d, {kptr}) >= 0; }}",
        f"static void tt_unlink_{m}({ct} *d, int64_t h) {{ int64_t e = d->slots[h]; d->slots[h] = {DELETED}; "
        f"if (!d->gone.len && !tt_reserve_{lb}(&d->gone, d->keys.len)) tt_out_of_memory(); "
        f"if (!d->gone.len) for (int64_t i = 0; i < d->keys.len; i++) tt_hold_{lb}(&d->gone, false); "
        f"d->gone.data[e] = true; d->used--; if (d->keys.len - d->used > d->used + 8) tt_reindex_{m}(d, 0); }}",
        f"static {v} tt_dpop_{m}({ct} *d, {karg}, int line) {{ int64_t h = tt_probe_{m}(d, {kptr}); "
        f"if (h < 0) {{ tt_key_error_{km}(k, line); return {zero(t.value)}; }} int64_t e = d->slots[h]; "
        f"{v} r = d->vals.data[e]; {drop_key} tt_unlink_{m}(d, h); return r; }}",
        f"static {v} tt_dpopd_{m}({ct} *d, {karg}, {v} dflt) {{ if (!tt_has_{m}(d, k)) return dflt; "
        f"{n.drop_default} return tt_dpop_{m}(d, k, 0); }}",
        f"static {opt} tt_dpopo_{m}({ct} *d, {karg}) {{ if (!tt_has_{m}(d, k)) return ({opt}){{0}}; "
        f"return {made_optional(t.value, f'tt_dpop_{m}(d, k, 0)')}; }}",
        f"static {pair} tt_popitem_{m}({ct} *d, int line) {{ int64_t e = d->keys.len - 1; "
        f'while (e >= 0 && !{live_last}) e--; if (e < 0) {{ tt_str s = tt_ascii_view("{EMPTY_POPITEM}", '
        f"{len(EMPTY_POPITEM)}); tt_key_error_str(&s, line); {pair} none; "
        f"none.f0 = {zero(t.key)}; none.f1 = {zero(t.value)}; return none; }} "
        f"int64_t h = tt_probe_{m}(d, &d->keys.data[e]); {pair} r = {{d->keys.data[e], d->vals.data[e]}}; "
        f"d->slots[h] = {DELETED}; d->used--; d->spent += d->keys.len - e; d->keys.len = d->vals.len = e; "
        "if (d->gone.len) d->gone.len = e; return r; }",
    ]


def whole_functions(t: DictT) -> list[str]:
    n = DictNames(t)
    m, ct, lk, lv, lb = n.m, n.ct, n.lk, n.lv, n.lb
    live = live_entry("&d->gone", "e")
    return [
        f"static void tt_{name}_{m}({ct} *d) {{ tt_compact_{m}(d); "
        f"for (int64_t e = 0; e < d->keys.len; e++) {{ {dropped_key(t)} {value} }} "
        f"tt_free(d->keys.data); tt_free(d->vals.data); tt_drop_{lb}(&d->gone); tt_free(d->slots); }}"
        for name, value in (("drop", dropped_value(t)), ("drop_lent", ""))
    ] + [
        f"static {ct} tt_copy_{m}({ct} *d) {{ {ct} r = ({ct}){{0}}; r.keys = tt_new_{lk}(d->used); "
        f"r.vals = tt_new_{lv}(d->used); for (int64_t e = 0; e < d->keys.len; e++) if ({live}) {{ "
        f"tt_push_{lk}(&r.keys, {duplicate(t.key, 'd->keys.data[e]')}); "
        f"tt_push_{lv}(&r.vals, {duplicate(t.value, 'd->vals.data[e]')}); }} r.used = d->used; "
        f"if (d->nslots && !tt_reindex_{m}(&r, 0)) tt_out_of_memory(); return r; }}",
    ]


def made_optional(t: Type, value: str) -> str:
    return value if isinstance(t, OptT) else f"tt_some_{mangle(OptT(t))}({value})"


def read_functions(t: DictT) -> list[str]:
    n = DictNames(t)
    m, ct, v = n.m, n.ct, n.v
    karg, kptr = passed(t.key, "k")
    live = live_entry("&d->gone", "e")
    defs = [
        f"static {v} *tt_lend_{m}({ct} *d, {karg}) {{ int64_t e = tt_find_{m}(d, {kptr}); "
        "return e < 0 ? NULL : &d->vals.data[e]; }"
    ]
    if immutable(t.value):
        opt = ctype(or_none(t.value))
        found = duplicate(t.value, "d->vals.data[e]")
        defs += [
            f"static {v} tt_get_{m}({ct} *d, {karg}, {v} dflt) {{ int64_t e = tt_find_{m}(d, {kptr}); "
            f"if (e < 0) return dflt; {n.drop_default} return {found}; }}",
            f"static {opt} tt_dget_{m}({ct} *d, {karg}) {{ int64_t e = tt_find_{m}(d, {kptr}); "
            f"return e < 0 ? ({opt}){{0}} : {made_optional(t.value, found)}; }}",
        ]
    defs += [
        f"static int64_t tt_nth_{m}({ct} *d, int64_t i) {{ "
        f"for (int64_t e = 0;; e++) if ({live} && i-- == 0) return e; }}",
    ]
    if printable(t):
        defs.append(
            f"static void tt_repr_{m}({ct} *d) {{ tt_out_char('{{'); bool first = true; "
            f'for (int64_t e = 0; e < d->keys.len; e++) if ({live}) {{ if (!first) tt_out_text(", "); '
            f'first = false; {repr_item(t.key, "&d->keys.data[e]")} tt_out_text(": "); '
            f"{repr_item(t.value, '&d->vals.data[e]')} }} tt_out_char('}}'); }}"
        )
    return defs


def dict_functions(t: DictT, equal: Container[str] = ()) -> list[str]:
    return [*index_functions(t, equal), *entry_functions(t), *whole_functions(t), *read_functions(t)]
