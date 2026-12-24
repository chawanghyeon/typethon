from typethon.codegen.c_names import list_names, mangle
from typethon.codegen.folds import EMPTY
from typethon.codegen.values import members
from typethon.middle.types import BOOL, FLOAT, INT, TEXTS, ClassT, ListT, TupleT, Type, ordered


def nan_test(t: Type, ptr: str) -> str | None:
    if t == FLOAT:
        return f"isnan(*{ptr})"
    if isinstance(t, TupleT):
        tests = [nan_test(e, f"&({ptr})->{name}") for e, name in members(t, {})]
        found = [x for x in tests if x is not None]
        return " || ".join(found) if found else None
    if isinstance(t, ListT) and nan_test(t.elem, "x") is not None:
        return f"tt_nan_{mangle(t)}({ptr})"
    return None


def sort_body(t: ListT, check: str) -> str:
    m, ct, _ = list_names(t)
    return f"static void tt_sort_{m}({ct} *l, bool desc, int line) {{ {check}tt_order_{m}(l, NULL, desc, line); }}"


def less_than(t: Type, a: str, b: str) -> str:
    if t in (INT, FLOAT, BOOL):
        return f"{a} < {b}"
    if t in TEXTS:
        return f"tt_str_cmp(&{a}, &{b}) < 0"
    if isinstance(t, ClassT):
        return f"tt_lt_{mangle(t)}(&{a}, &{b})"
    return f"tt_cmp_{mangle(t)}(&{a}, &{b}, TT_LT)"


def order_by_functions(t: ListT, lesser: frozenset[str]) -> list[str]:
    if not (ordered(t.elem) or (isinstance(t.elem, ClassT) and t.elem.name in lesser)):
        return []
    m, ct, e = list_names(t)
    nan = nan_test(t.elem, "&k->data[i]")
    found = (
        []
        if nan is None
        else [
            f"static bool tt_nan_{m}({ct} *k) {{ for (int64_t i = 0; i < k->len; i++) if ({nan}) return true; "
            "return false; }"
        ]
    )

    def check(items: str, failed: str) -> str:
        if nan is None:
            return ""
        return (
            f'if (tt_nan_{m}({items})) {{ tt_raise(TT_VALUE_ERROR, "a sort key is nan, which has no order", line); '
            f"return{failed}; }} "
        )

    def best(name: str, better: str) -> str:
        return (
            f"static int64_t tt_{name}_at_{m}({ct} *k, int line) {{ if (k->len == 0) {{ "
            f'tt_raise(TT_VALUE_ERROR, "{name}() {EMPTY}", line); return -1; }} '
            f"int64_t b = 0; for (int64_t i = 1; i < k->len; i++) if ({better}) b = i; return b; }}"
        )

    def before(a: str, b: str) -> str:
        return f"(desc ? {less_than(t.elem, b, a)} : {less_than(t.elem, a, b)})"

    move = "if (p) {0}; "
    return [
        *found,
        f"static void tt_order_{m}({ct} *k, int64_t *p, bool desc, int line) {{ int64_t n = k->len; "
        "for (int64_t lo = 0; lo < n; lo += 24) { int64_t hi = lo + 24 < n ? lo + 24 : n; "
        f"for (int64_t i = lo + 1; i < hi; i++) {{ {e} x = k->data[i]; int64_t xi = p ? p[i] : 0, j = i; "
        f"while (j > lo && {before('x', 'k->data[j - 1]')}) {{ k->data[j] = k->data[j - 1]; "
        + move.format("p[j] = p[j - 1]")
        + "j--; } k->data[j] = x; "
        + move.format("p[j] = xi")
        + "} } "
        f"{e} *te = tt_alloc((size_t)tt_size(0, n + 1, sizeof({e}))); "
        "int64_t *tp = p ? tt_alloc((size_t)tt_size(0, n + 1, sizeof(int64_t))) : NULL; "
        "for (int64_t w = 24; w < n; w *= 2) for (int64_t lo = 0; lo + w < n; lo += 2 * w) { "
        "int64_t mid = lo + w, hi = lo + 2 * w < n ? lo + 2 * w : n, i = lo, j = mid, o = lo; "
        f"while (i < mid && j < hi) {{ int64_t s = {before('k->data[j]', 'k->data[i]')} ? j++ : i++; "
        "te[o] = k->data[s]; " + move.format("tp[o] = p[s]") + "o++; } "
        "while (i < mid) { te[o] = k->data[i]; " + move.format("tp[o] = p[i]") + "o++; i++; } "
        "while (j < hi) { te[o] = k->data[j]; " + move.format("tp[o] = p[j]") + "o++; j++; } "
        f"memcpy(&k->data[lo], &te[lo], sizeof({e}) * (size_t)(hi - lo)); "
        + move.format("memcpy(&p[lo], &tp[lo], sizeof(int64_t) * (size_t)(hi - lo))")
        + "} tt_free(te); tt_free(tp); }",
        sort_body(t, check("l", "")),
        f"static int64_t *tt_rank_{m}({ct} *k, bool desc, int line) {{ {check('k', ' NULL')}"
        "int64_t *p = tt_alloc((size_t)tt_size(0, k->len + 1, sizeof(int64_t))); "
        f"for (int64_t i = 0; i < k->len; i++) p[i] = i; tt_order_{m}(k, p, desc, line); return p; }}",
        best("max", less_than(t.elem, "k->data[b]", "k->data[i]")),
        best("min", less_than(t.elem, "k->data[i]", "k->data[b]")),
        f"static {ct} tt_sorted_{m}({ct} *c, bool desc, int line) {{ {ct} l = tt_copy_{m}(c); "
        f"tt_sort_{m}(&l, desc, line); return l; }}",
    ]
