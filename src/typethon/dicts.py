from typethon.c_types import ctype, drop, mangle, passed, printable, repr_item
from typethon.types import DictT, ListT, is_copy


def dict_functions(t: DictT) -> list[str]:
    m, ct, k, v = mangle(t), ctype(t), ctype(t.key), ctype(t.value)
    km, lk, lv = mangle(t.key), mangle(ListT(t.key)), mangle(ListT(t.value))
    karg, kptr = passed(t.key, "k")
    owned_key = "k" if is_copy(t.key) else f"tt_copy_{km}(k)"
    drop_value = "" if is_copy(t.value) else drop(t.value, "&d->vals.data[e]")
    drop_key = "" if is_copy(t.key) else drop(t.key, "&d->keys.data[e]")
    drop_owned_key = "" if is_copy(t.key) else drop(t.key, "&k")
    defs = [
        f"static void tt_slot_{m}({ct} *d, int64_t e) {{ uint64_t mask = (uint64_t)d->nslots - 1; "
        f"uint64_t h = tt_hash_{km}(&d->keys.data[e]) & mask; while (d->slots[h] >= 0) h = (h + 1) & mask; "
        f"d->slots[h] = e; }}",
        f"static void tt_reindex_{m}({ct} *d) {{ int64_t n = 8; while (n < d->keys.len * 2 + 2) n *= 2; "
        f"tt_free(d->slots); d->slots = tt_new_slots(n); d->nslots = n; "
        f"for (int64_t e = 0; e < d->keys.len; e++) tt_slot_{m}(d, e); }}",
        f"static int64_t tt_find_{m}({ct} *d, {k} *k) {{ if (!d->nslots) return -1; "
        f"uint64_t mask = (uint64_t)d->nslots - 1; for (uint64_t h = tt_hash_{km}(k) & mask;; h = (h + 1) & mask) "
        f"{{ int64_t e = d->slots[h]; if (e < 0) return -1; if (tt_eq_{km}(&d->keys.data[e], k)) return e; }} }}",
        f"static void tt_put_{m}({ct} *d, {k} k, {v} v) {{ int64_t e = tt_find_{m}(d, &k); "
        f"if (e >= 0) {{ {drop_owned_key} {drop_value} d->vals.data[e] = v; return; }} "
        f"tt_push_{lk}(&d->keys, k); tt_push_{lv}(&d->vals, v); "
        f"if (d->keys.len * 2 + 2 > d->nslots) tt_reindex_{m}(d); else tt_slot_{m}(d, d->keys.len - 1); }}",
        f"static void tt_set_{m}({ct} *d, {karg}, {v} v) {{ int64_t e = tt_find_{m}(d, {kptr}); "
        f"if (e >= 0) {{ {drop_value} d->vals.data[e] = v; return; }} tt_put_{m}(d, {owned_key}, v); }}",
        f"static int64_t tt_index_{m}({ct} *d, {karg}, int line) {{ int64_t e = tt_find_{m}(d, {kptr}); "
        f"if (e < 0) tt_key_error_{km}(k, line); return e; }}",
        f"static bool tt_has_{m}({ct} *d, {karg}) {{ return tt_find_{m}(d, {kptr}) >= 0; }}",
        f"static {v} tt_dpop_{m}({ct} *d, {karg}, int line) {{ int64_t e = tt_index_{m}(d, k, line); "
        f"if (e < 0) return ({v}){{0}}; "
        f"{v} r = d->vals.data[e]; {drop_key} int64_t rest = d->keys.len - e - 1; "
        f"memmove(&d->keys.data[e], &d->keys.data[e + 1], sizeof({k}) * (size_t)rest); "
        f"memmove(&d->vals.data[e], &d->vals.data[e + 1], sizeof({v}) * (size_t)rest); "
        f"d->keys.len--; d->vals.len--; tt_reindex_{m}(d); return r; }}",
        f"static void tt_drop_{m}({ct} *d) {{ tt_drop_{lk}(&d->keys); tt_drop_{lv}(&d->vals); tt_free(d->slots); }}",
        f"static {ct} tt_copy_{m}({ct} *d) {{ {ct} r; r.keys = tt_copy_{lk}(&d->keys); "
        f"r.vals = tt_copy_{lv}(&d->vals); r.slots = NULL; r.nslots = 0; "
        f"if (d->nslots) tt_reindex_{m}(&r); return r; }}",
    ]
    if is_copy(t.value):
        defs.append(
            f"static {v} tt_get_{m}({ct} *d, {karg}, {v} dflt) {{ int64_t e = tt_find_{m}(d, {kptr}); "
            f"return e < 0 ? dflt : d->vals.data[e]; }}"
        )
    if printable(t):
        defs.append(
            f"static void tt_repr_{m}({ct} *d) {{ tt_out_char('{{'); for (int64_t i = 0; i < d->keys.len; i++) "
            f'{{ if (i) tt_out_text(", "); {repr_item(t.key, "&d->keys.data[i]")} tt_out_text(": "); '
            f"{repr_item(t.value, '&d->vals.data[i]')} }} tt_out_char('}}'); }}"
        )
    return defs
