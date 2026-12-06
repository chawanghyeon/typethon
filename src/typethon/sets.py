import sys

from typethon.c_types import ctype, drop, mangle, repr_item
from typethon.types import BOOL, INT, ListT, SetT, is_copy

HASHES = {
    INT: "uint64_t a = *k < 0 ? -(uint64_t)*k : (uint64_t)*k; int64_t h = (int64_t)(a % 2305843009213693951ULL); "
    "if (*k < 0) h = -h; return h == -1 ? -2 : h;",
    BOOL: "return *k;",
}
REBUILT = sys.version_info < (3, 14)


def set_functions(t: SetT) -> list[str]:
    m, ct, e, lk = mangle(t), ctype(t), ctype(t.elem), mangle(ListT(t.elem))
    karg, kptr = (f"{e} k", "&k") if is_copy(t.elem) else (f"{e} *k", "k")
    em = mangle(t.elem)
    owned = is_copy(t.elem)
    drop_slot = "" if owned else f"if (s->live[j] == 1) {drop(t.elem, '&s->keys.data[j]')}"
    drop_key = "" if owned else drop(t.elem, "&s->keys.data[j]")
    copy_key = "o->keys.data[j]" if owned else f"tt_copy_{em}(&o->keys.data[j])"
    hashed = HASHES.get(t.elem, "return (int64_t)tt_hash_str(k);")
    alloc = "tt_alloc((size_t)tt_size(0, n, {}, 0))"
    rebuild = (
        f"{ct} r = {{0}}; for (int64_t j = 0; j < o->keys.len; j++) if (o->live[j] == 1) tt_add_{m}(&r, {copy_key}); "
        f"{ct} s = tt_copy_{m}(&r); tt_drop_{m}(&r); return s;"
    )
    return [
        f"static int64_t tt_shash_{m}({e} *k) {{ {hashed} }}",
        f"static bool tt_sprobe_{m}({ct} *s, {e} *k, int64_t h, int64_t *slot) {{ "
        "uint64_t mask = (uint64_t)s->keys.len - 1, perturb = (uint64_t)h, i = (uint64_t)h & mask; int64_t free = -1; "
        "for (;;) { uint64_t last = i + 9 <= mask ? i + 9 : i; for (uint64_t j = i; j <= last; j++) { "
        "if (!s->live[j]) { *slot = free >= 0 ? free : (int64_t)j; return false; } "
        "if (s->live[j] == 2) free = (int64_t)j; "
        f"else if (s->hashes[j] == h && tt_eq_{em}(&s->keys.data[j], k)) {{ *slot = (int64_t)j; return true; }} }} "
        "perturb >>= 5; i = (i * 5 + 1 + perturb) & mask; } }",
        f"static void tt_sput_{m}({ct} *s, int64_t j, {e} k, int64_t h) {{ "
        "s->keys.data[j] = k; s->hashes[j] = h; s->live[j] = 1; }",
        f"static void tt_sresize_{m}({ct} *s, int64_t minused) {{ int64_t n = 8; while (n <= minused) n *= 2; "
        "if (n == 8 && s->keys.len == 8 && s->fill == s->used) return; "
        f"{ct} o = *s; s->keys = tt_new_{lk}(n); s->keys.len = n; s->hashes = {alloc.format('sizeof(int64_t)')}; "
        f"s->live = {alloc.format('1')}; memset(s->live, 0, (size_t)n); s->fill = s->used; "
        "for (int64_t j = 0; j < o.keys.len; j++) if (o.live[j] == 1) { int64_t at; "
        f"tt_sprobe_{m}(s, &o.keys.data[j], o.hashes[j], &at); tt_sput_{m}(s, at, o.keys.data[j], o.hashes[j]); }} "
        "tt_free(o.keys.data); tt_free(o.hashes); tt_free(o.live); }",
        f"static void tt_add_{m}({ct} *s, {e} k) {{ if (!s->keys.len) tt_sresize_{m}(s, 0); "
        f"int64_t h = tt_shash_{m}(&k), j; if (tt_sprobe_{m}(s, &k, h, &j)) {{ {'' if owned else drop(t.elem, '&k')} "
        f"return; }} bool unused = !s->live[j]; tt_sput_{m}(s, j, k, h); s->used++; "
        f"if (unused && ++s->fill * 5 >= (s->keys.len - 1) * 3) "
        f"tt_sresize_{m}(s, s->used > 50000 ? s->used * 2 : s->used * 4); }}",
        f"static bool tt_has_{m}({ct} *s, {karg}) {{ int64_t j; "
        f"return s->keys.len && tt_sprobe_{m}(s, {kptr}, tt_shash_{m}({kptr}), &j); }}",
        f"static bool tt_sdel_{m}({ct} *s, {e} *k) {{ int64_t j; "
        f"if (!s->keys.len || !tt_sprobe_{m}(s, k, tt_shash_{m}(k), &j)) return false; "
        f"{drop_key} s->live[j] = 2; s->used--; return true; }}",
        f"static void tt_discard_{m}({ct} *s, {karg}) {{ tt_sdel_{m}(s, {kptr}); }}",
        f"static void tt_remove_{m}({ct} *s, {karg}, int line) {{ "
        f"if (!tt_sdel_{m}(s, {kptr})) tt_key_error_{em}(k, line); }}",
        f"static {e} tt_pop_{m}({ct} *s, int line) {{ if (!s->used) {{ "
        f'tt_key_error_str(&(tt_str){{(char *)"pop from an empty set", 21}}, line); return ({e}){{0}}; }} '
        "uint64_t mask = (uint64_t)s->keys.len - 1, j = (uint64_t)s->finger & mask; "
        "while (s->live[j] != 1) j = (j + 1) & mask; "
        "s->live[j] = 2; s->used--; s->finger = (int64_t)j + 1; return s->keys.data[j]; }",
        f"static void tt_drop_{m}({ct} *s) {{ for (int64_t j = 0; j < s->keys.len; j++) {{ {drop_slot} }} "
        "tt_free(s->keys.data); tt_free(s->hashes); tt_free(s->live); }",
        f"static void tt_clear_{m}({ct} *s) {{ int64_t finger = s->finger; tt_drop_{m}(s); "
        f"*s = ({ct}){{0}}; s->finger = finger; }}",
        f"static {ct} tt_copy_{m}({ct} *o) {{ {ct} s = {{0}}; if (!o->used) return s; "
        f"tt_sresize_{m}(&s, o->used * 5 >= 21 ? o->used * 2 : 0); "
        "bool same = s.keys.len == o->keys.len && o->fill == o->used; "
        f"for (int64_t j = 0; j < o->keys.len; j++) if (o->live[j] == 1) {{ {e} k = {copy_key}; int64_t at = j; "
        f"if (!same) tt_sprobe_{m}(&s, &k, o->hashes[j], &at); tt_sput_{m}(&s, at, k, o->hashes[j]); }} "
        "s.fill = s.used = o->used; return s; }",
        f"static {ct} tt_frozen_{m}({ct} *o) {{ {rebuild if REBUILT else f'return tt_copy_{m}(o);'} }}",
        f'static void tt_repr_{m}({ct} *s) {{ if (!s->used) {{ tt_out_text("set()"); return; }} '
        "tt_out_char('{'); bool first = true; for (int64_t j = 0; j < s->keys.len; j++) if (s->live[j] == 1) { "
        f'if (!first) tt_out_text(", "); first = false; {repr_item(t.elem, "&s->keys.data[j]")} }} '
        "tt_out_char('}'); }",
    ]
