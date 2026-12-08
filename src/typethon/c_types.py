import re
import sys
from dataclasses import dataclass

from typethon.mir import (
    Body,
)
from typethon.program import Program
from typethon.types import (
    BOOL,
    COMPOUND,
    EXCEPTION,
    FLOAT,
    INT,
    STR,
    ClassT,
    DictT,
    Fields,
    ListT,
    OptT,
    Prim,
    SetT,
    TupleT,
    Type,
    components,
    dict_fields,
    embedded,
    hashable,
    is_copy,
    ordered,
    printable,
    searchable,
)

C_PRIMS = {INT: "int64_t", FLOAT: "double", BOOL: "bool"}
IDENTIFIER = re.compile(r"\b[A-Za-z_]\w*")


EMPTY_SEPARATOR = 'if (sep && sep->len == 0) { tt_raise(TT_VALUE_ERROR, "empty separator", line); return r; } '
STR_LIST_DEFS = [
    "static tt_L_str tt_str_split(tt_str *s, tt_str *sep, int64_t limit, int line) { tt_L_str r = {0}; "
    f"{EMPTY_SEPARATOR}r = tt_new_L_str(0); int64_t i = 0; if (limit < 0) limit = INT64_MAX; "
    "if (!sep) { tt_str w; while (limit-- != 0 && tt_str_split_next(s, &i, &w)) tt_push_L_str(&r, w); "
    "i = tt_skip(s, i, true); if (i < s->len) tt_push_L_str(&r, tt_str_new(s->ptr + i, s->len - i)); return r; } "
    "tt_needle nd = tt_needle_of(sep); "
    "for (int64_t k; limit-- != 0 && (k = tt_needle_find(&nd, s, i)) >= 0; i = k + sep->len) "
    "tt_push_L_str(&r, tt_str_new(s->ptr + i, k - i)); "
    "tt_push_L_str(&r, tt_str_new(s->ptr + i, s->len - i)); return r; }",
    "static tt_L_str tt_str_rsplit(tt_str *s, tt_str *sep, int64_t limit, int line) { tt_L_str r = {0}; "
    f"{EMPTY_SEPARATOR}r = tt_new_L_str(0); int64_t n = s->len, e = n; if (limit < 0) limit = INT64_MAX; "
    "if (!sep) { while (limit-- != 0 && (e = tt_skip_back(s, e, true)) > 0) { int64_t b = tt_skip_back(s, e, false); "
    "tt_push_L_str(&r, tt_str_new(s->ptr + b, e - b)); e = b; } e = tt_skip_back(s, e, true); "
    "if (e > 0) tt_push_L_str(&r, tt_str_new(s->ptr, e)); } else { "
    "tt_str rs = tt_reversed_bytes(s), rp = tt_reversed_bytes(sep); tt_needle nd = tt_needle_of(&rp); int64_t i = 0; "
    "for (int64_t k; limit-- != 0 && (k = tt_needle_find(&nd, &rs, i)) >= 0; i = k + sep->len) "
    "tt_push_L_str(&r, tt_str_new(s->ptr + n - k, k - i)); "
    "tt_push_L_str(&r, tt_str_new(s->ptr, n - i)); tt_free(rs.ptr); tt_free(rp.ptr); } "
    "tt_reverse_L_str(&r); return r; }",
    "static tt_L_str tt_str_splitlines(tt_str *s) { tt_L_str r = tt_new_L_str(0); int64_t start = 0, b = 0, w; "
    "while (b < s->len) { uint32_t c = tt_char_at(s, b, &w); b += w; if (!tt_line_break(c)) continue; "
    "tt_push_L_str(&r, tt_str_new(s->ptr + start, b - w - start)); "
    "if (c == '\\r' && b < s->len && s->ptr[b] == '\\n') b++; start = b; } "
    "if (start < s->len) tt_push_L_str(&r, tt_str_new(s->ptr + start, s->len - start)); return r; }",
]
PARTED = TupleT((STR, STR, STR))


def partition_functions(ct: str) -> list[str]:
    empty, whole = 'tt_str_new("", 0)', "tt_str_new(s->ptr, s->len)"
    return [
        f"static {ct} tt_str_{name}(tt_str *s, tt_str *sep, int line) {{ {ct} r = {{0}}; {EMPTY_SEPARATOR}"
        f"int64_t k = {find}; if (k < 0) return ({ct}){{{missing}}}; "
        f"return ({ct}){{tt_str_new(s->ptr, k), tt_str_new(sep->ptr, sep->len), "
        "tt_str_new(s->ptr + k + sep->len, s->len - k - sep->len)}; }"
        for name, find, missing in (
            ("partition", "tt_str_find_from(s, sep, 0)", f"{whole}, {empty}, {empty}"),
            ("rpartition", "tt_str_rfind(s, sep)", f"{empty}, {empty}, {whole}"),
        )
    ]


PREFIXES: dict[type, str] = {ListT: "L_", SetT: "S_", OptT: "O_"}


def mangle(t: Type) -> str:
    if isinstance(t, ListT | SetT | OptT):
        return PREFIXES[type(t)] + mangle(components(t)[0])
    if isinstance(t, DictT):
        return f"D_{mangle(t.key)}_{mangle(t.value)}"
    if isinstance(t, ClassT):
        return "C_" + t.name
    if isinstance(t, TupleT):
        return "T" + "".join(f"{len(m)}{m}" for m in map(mangle, t.elems))
    return t.name


def ctype(t: Type) -> str:
    return C_PRIMS.get(t) or "tt_" + mangle(t)


def drop(t: Type, ptr: str) -> str:
    return f"tt_drop_{mangle(t)}({ptr});"


def str_item(t: Type, ptr: str) -> str:
    if t == STR:
        return f"tt_print_str({ptr});"
    if isinstance(t, OptT):
        return f"tt_print_{mangle(t)}({ptr});"
    return repr_item(t, ptr)


def repr_item(t: Type, ptr: str) -> str:
    if isinstance(t, COMPOUND):
        return f"tt_repr_{mangle(t)}({ptr});"
    if t == STR:
        return f"tt_repr_str({ptr});"
    assert isinstance(t, Prim)
    return f"tt_print_{t.name}(*{ptr});"


def captured(shown: str) -> str:
    return f"tt_text text = {{0}}; tt_text *was = tt_capture(&text); {shown} tt_capture(was);"


def raise_shown(error: str, shown: str, after: str) -> str:
    return f"{captured(shown)} tt_raise_text({error}, &text, text.len, line); {after}"


def shown_functions(t: Type) -> list[str]:
    arg, ptr = passed(t, "p")
    return [
        f"static tt_str tt_{name}_of_{mangle(t)}({arg}) {{ {captured(item(t, ptr))} return tt_text_str(&text); }}"
        for name, item in (("str", str_item), ("repr", repr_item))
    ]


def not_in_list(t: Type, ptr: str) -> str:
    if sys.version_info >= (3, 14):
        return 'tt_raise(TT_VALUE_ERROR, "list.index(x): x not in list", line);'
    return raise_shown("TT_VALUE_ERROR", f'{repr_item(t, ptr)} tt_out_text(" is not in list");', "")


EMPTY = "arg is an empty sequence" if sys.version_info < (3, 12) else "iterable argument is empty"


COMPENSATE = (
    "double t = s + x; if (fabs(s) >= fabs(x)) c += (s - t) + x; else c += (x - t) + s; s = t;"
    if sys.version_info >= (3, 12)
    else "s += x;"
)


def list_names(t: ListT) -> tuple[str, str, str]:
    return mangle(t), ctype(t), ctype(t.elem)


def reduce_functions(t: ListT) -> list[str]:
    m, ct, e = list_names(t)
    defs: list[str] = []
    if t.elem == INT:
        defs.append(
            f"static int64_t tt_sum_{m}({ct} *l, int64_t s, int line) {{ "
            "for (int64_t i = 0; i < l->len; i++) "
            "if (__builtin_add_overflow(s, l->data[i], &s)) { tt_too_big(line); break; } "
            "return s; }"
        )
    if t.elem == FLOAT:
        defs.append(
            f"static double tt_sum_{m}({ct} *l, double s, int line) {{ double c = 0.0; "
            "for (int64_t i = 0; i < l->len; i++) "
            f"{{ double x = l->data[i]; {COMPENSATE} }} if (c != 0.0 && isfinite(c)) s += c; return s; }}"
        )
    if t.elem == BOOL:
        for name, hit, found in (("any", "l->data[i]", "true"), ("all", "!l->data[i]", "false")):
            missing = "false" if found == "true" else "true"
            defs.append(
                f"static bool tt_{name}_{m}({ct} *l) {{ for (int64_t i = 0; i < l->len; i++) "
                f"if ({hit}) return {found}; return {missing}; }}"
            )
    if t.elem in (INT, FLOAT, STR):
        less = f"tt_lt_{mangle(t.elem)}"
        for name, better in (
            ("max", f"{less}(&l->data[best], &l->data[i])"),
            ("min", f"{less}(&l->data[i], &l->data[best])"),
        ):
            result = "tt_copy_str(&l->data[best])" if t.elem == STR else "l->data[best]"
            defs.append(
                f"static {e} tt_{name}_{m}({ct} *l, int line) {{ if (l->len == 0) {{ "
                f'tt_raise(TT_VALUE_ERROR, "{name}() {EMPTY}", line); return ({e}){{0}}; }} '
                f"int64_t best = 0; for (int64_t i = 1; i < l->len; i++) if ({better}) best = i; return {result}; }}"
            )
            unused = "" if is_copy(t.elem) else drop(t.elem, "&dflt")
            defs.append(
                f"static {e} tt_{name}_or_{m}({ct} *l, {e} dflt) {{ if (l->len == 0) return dflt; "
                f"{unused} return tt_{name}_{m}(l, 0); }}"
            )
    return defs


def list_functions(t: ListT) -> list[str]:
    m, ct, e = list_names(t)
    copy_from, item_copy = duplicate(t.elem, "r->data[i]"), duplicate(t.elem, "l->data[i]")
    elem_drop = "" if is_copy(t.elem) else f"for (int64_t i = 0; i < l->len; i++) {drop(t.elem, '&l->data[i]')} "
    if is_copy(t.elem):
        copy = f"if (l->len) memcpy(r.data, l->data, sizeof({e}) * (size_t)l->len);"
    else:
        copy = f"for (int64_t i = 0; i < l->len; i++) r.data[i] = tt_copy_{mangle(t.elem)}(&l->data[i]);"
    defs = [
        f"static {ct} tt_new_{m}(int64_t cap) {{ {ct} l; l.len = 0; l.cap = cap; "
        f"l.data = cap ? tt_alloc((size_t)tt_size(0, cap, sizeof({e}))) : NULL; return l; }}",
        f"static void tt_push_{m}({ct} *l, {e} v) {{ if (l->len == l->cap) {{ "
        "l->cap = tt_grown(l->cap, l->len + 1, 4); "
        f"l->data = tt_realloc(l->data, (size_t)tt_size(0, l->cap, sizeof({e}))); }} l->data[l->len++] = v; }}",
        f"static {e} tt_pop_{m}({ct} *l, int line) {{ "
        f'if (l->len == 0) {{ tt_raise(TT_INDEX_ERROR, "pop from empty list", line); return ({e}){{0}}; }} '
        "return l->data[--l->len]; }",
        f"static {e} tt_pop_at_{m}({ct} *l, int64_t i, const char *msg, int line) {{ "
        f"if (!tt_check_index(&i, l->len, msg, line)) return ({e}){{0}}; {e} v = l->data[i]; "
        f"memmove(&l->data[i], &l->data[i + 1], sizeof({e}) * (size_t)(l->len - i - 1)); l->len--; return v; }}",
        f"static void tt_insert_{m}({ct} *l, int64_t i, {e} v) {{ i = tt_clamp_index(i, l->len); "
        f"tt_push_{m}(l, v); "
        f"memmove(&l->data[i + 1], &l->data[i], sizeof({e}) * (size_t)(l->len - 1 - i)); l->data[i] = v; }}",
        f"static void tt_swap_{m}({ct} *l, int64_t i, int64_t j, int line) {{ "
        "if (!tt_check_index(&i, l->len, TT_LIST_INDEX, line) || !tt_check_index(&j, l->len, TT_LIST_INDEX, line)) "
        f"return; {e} t = l->data[i]; l->data[i] = l->data[j]; l->data[j] = t; }}",
        f"static {e} *tt_at_{m}({ct} *l, int64_t i) {{ return &l->data[i]; }}",
        f"static void tt_permute_{m}({ct} *l, int64_t *p) {{ if (!p) return; "
        f"{e} *t = tt_alloc((size_t)tt_size(0, l->len + 1, sizeof({e}))); "
        "for (int64_t i = 0; i < l->len; i++) t[i] = l->data[p[i]]; "
        f"if (l->len) memcpy(l->data, t, sizeof({e}) * (size_t)l->len); tt_free(t); tt_free(p); }}",
        f"static {ct} tt_permuted_{m}({ct} l, int64_t *p) {{ tt_permute_{m}(&l, p); return l; }}",
        f"static {e} tt_take_{m}({ct} l, int64_t i, int line) {{ "
        f'{e} v = i < 0 ? ({e}){{0}} : tt_pop_at_{m}(&l, i, "", line); tt_drop_{m}(&l); return v; }}',
        f"static void tt_drop_{m}({ct} *l) {{ {elem_drop}tt_free(l->data); }}",
        f"static void tt_clear_{m}({ct} *l) {{ {elem_drop}l->len = 0; }}",
        f"static {ct} tt_copy_{m}({ct} *l) {{ {ct} r = tt_new_{m}(l->len); {copy} r.len = l->len; return r; }}",
        f"static {ct} tt_slice_{m}({ct} *l, int64_t a, int64_t b) {{ a = tt_clamp_index(a, l->len); "
        f"b = tt_clamp_index(b, l->len); {ct} r = tt_new_{m}(b > a ? b - a : 0); "
        f"for (int64_t i = a; i < b; i++) tt_push_{m}(&r, {item_copy}); return r; }}",
        f"static {ct} tt_step_{m}({ct} *l, int64_t a, int64_t b, int64_t step, int64_t given, int line) {{ "
        f"int64_t k = tt_slice_count(&a, &step, b, given, l->len, line); {ct} r = tt_new_{m}(k); "
        f"for (int64_t j = 0; j < k; j++) {{ int64_t i = a + j * step; tt_push_{m}(&r, {item_copy}); }} return r; }}",
        f"static void tt_reverse_{m}({ct} *l) {{ for (int64_t i = 0, j = l->len - 1; i < j; i++, j--) "
        f"{{ {e} t = l->data[i]; l->data[i] = l->data[j]; l->data[j] = t; }} }}",
        f"static {ct} tt_repeat_{m}({ct} *l, int64_t n, int line) {{ int64_t k = n > 0 && l->len ? n : 0; "
        f"if (!tt_size_fits(0, l->len, k, line) || !tt_size_fits(0, l->len * k, sizeof({e}), line)) "
        f"return ({ct}){{0}}; "
        f"{ct} r = tt_new_{m}(l->len * k); for (int64_t c = 0; c < k; c++) "
        f"for (int64_t i = 0; i < l->len; i++) tt_push_{m}(&r, {item_copy}); return r; }}",
        f"static void tt_extend_{m}({ct} *l, {ct} *r) {{ int64_t n = r->len; "
        f"for (int64_t i = 0; i < n; i++) tt_push_{m}(l, {copy_from}); }}",
        f"static {ct} tt_concat_{m}({ct} *a, {ct} *b) {{ {ct} r = tt_new_{m}(a->len + b->len); "
        f"tt_extend_{m}(&r, a); tt_extend_{m}(&r, b); return r; }}",
    ]
    defs += order_by_functions(t)
    if searchable(t.elem):
        key, item = passed(t.elem, "v")
        find = f"tt_find_in_{m}(l, {item})"
        searches = [
            f"static int64_t tt_find_in_{m}({ct} *l, {e} *v) {{ for (int64_t i = 0; i < l->len; i++) "
            f"if (tt_eq_{mangle(t.elem)}(&l->data[i], v)) return i; return -1; }}",
            f"static bool tt_in_{m}({ct} *l, {key}) {{ return {find} >= 0; }}",
            f"static int64_t tt_index_{m}({ct} *l, {key}, int line) {{ int64_t i = {find}; "
            f"if (i < 0) {{ {not_in_list(t.elem, item)} }} return i; }}",
            f"static int64_t tt_count_{m}({ct} *l, {key}) {{ int64_t n = 0; for (int64_t i = 0; i < l->len; i++) "
            f"n += tt_eq_{mangle(t.elem)}(&l->data[i], {item}); return n; }}",
            f"static void tt_remove_{m}({ct} *l, {key}, int line) {{ int64_t i = {find}; "
            f'if (i < 0) {{ tt_raise(TT_VALUE_ERROR, "list.remove(x): x not in list", line); return; }} '
            f'{e} x = tt_pop_at_{m}(l, i, "", line); '
            f"{'(void)x;' if is_copy(t.elem) else drop(t.elem, '&x')} }}",
        ]
        defs += searches
    if t.elem in (INT, FLOAT):
        other, cmp = ("double", "tt_cmp_if") if t.elem == INT else ("int64_t", "tt_cmp_fi")
        defs.append(
            f"static bool tt_in_mixed_{m}({ct} *l, {other} v) {{ for (int64_t i = 0; i < l->len; i++) "
            f"if ({cmp}(l->data[i], v) == 0) return true; return false; }}"
        )
    defs += reduce_functions(t)
    if t == ListT(STR):
        defs += STR_LIST_DEFS
    if printable(t):
        item = repr_item(t.elem, "&l->data[i]")
        defs.append(
            f"static void tt_repr_{m}({ct} *l) {{ tt_out_char('['); for (int64_t i = 0; i < l->len; i++) "
            f"{{ if (i) tt_out_text(\", \"); {item} }} tt_out_char(']'); }}"
        )
    return defs


def prototype(definition: str) -> str:
    return definition[: definition.index(") {") + 1] + ";"


def defined_name(definition: str) -> str:
    return definition[: definition.index("(")].split()[-1].lstrip("*")


def used_definitions(definitions: list[str], roots: list[str]) -> list[str]:
    named = {defined_name(d): d for d in definitions}
    kept: set[str] = set()
    pending = list(roots)
    while pending:
        for name in IDENTIFIER.findall(pending.pop()):
            if name in named and name not in kept:
                kept.add(name)
                pending.append(named[name])
    return [d for d in definitions if defined_name(d) in kept]


def members(t: Type, fields: Fields) -> list[tuple[Type, str]]:
    if isinstance(t, TupleT):
        return [(e, f"f{i}") for i, e in enumerate(t.elems)]
    assert isinstance(t, ClassT)
    return [(ft, f"f_{fn}") for fn, ft in fields[t.name].items()]


def unequal(t: Type, a: str, b: str) -> str:
    return f"if (!tt_eq_{mangle(t)}(&{a}, &{b})) return false;"


def equality_body(t: Type, fields: Fields) -> str:
    if isinstance(t, ListT):
        each = unequal(t.elem, "a->data[i]", "b->data[i]")
        return f"if (a->len != b->len) return false; for (int64_t i = 0; i < a->len; i++) {each}"
    if isinstance(t, OptT):
        return f"if (a->has != b->has) return false; if (!a->has) return true; {unequal(t.inner, 'a->val', 'b->val')}"
    if isinstance(t, DictT):
        return (
            "if (a->used != b->used) return false; for (int64_t i = 0; i < a->keys.len; i++) "
            f"if ({live_entry('&a->gone', 'i')}) "
            f"{{ int64_t e = tt_find_{mangle(t)}(b, &a->keys.data[i]); if (e < 0) return false; "
            f"{unequal(t.value, 'a->vals.data[i]', 'b->vals.data[e]')} }}"
        )
    if isinstance(t, SetT):
        key = "a->keys.data[i]" if is_copy(t.elem) else "&a->keys.data[i]"
        return (
            "if (a->used != b->used) return false; for (int64_t i = 0; i < a->keys.len; i++) "
            f"if (a->live[i] == 1 && !tt_has_{mangle(t)}(b, {key})) return false;"
        )
    return " ".join(unequal(e, f"a->{name}", f"b->{name}") for e, name in members(t, fields))


def equality_functions(t: Type, fields: Fields) -> list[str]:
    m, ct = mangle(t), ctype(t)
    head = f"static bool tt_eq_{m}({ct} *a, {ct} *b)"
    return [f"{head} {{ (void)a; (void)b; {equality_body(t, fields)} return true; }}"]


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
    if t == STR:
        return f"tt_str_cmp(&{a}, &{b}) < 0"
    return f"tt_cmp_{mangle(t)}(&{a}, &{b}, TT_LT)"


def order_by_functions(t: ListT) -> list[str]:
    if not ordered(t.elem):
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
        sorted_function(m, ct, t, f"tt_copy_{m}(c)"),
    ]


def sorted_function(m: str, ct: str, t: ListT, items: str) -> str:
    return (
        f"static {ctype(t)} tt_sorted_{m}({ct} *c, bool desc, int line) {{ {ctype(t)} l = {items}; "
        f"tt_sort_{mangle(t)}(&l, desc, line); return l; }}"
    )


def order_functions(t: ListT | TupleT) -> list[str]:
    if not ordered(t):
        return []
    if isinstance(t, ListT):
        pairs = [(t.elem, "a->data[i]", "b->data[i]")]
        head = "for (int64_t i = 0; i < a->len && i < b->len; i++) "
        tail = "tt_order(tt_sign(a->len, b->len), op)"
    else:
        pairs = [(e, f"a->{name}", f"b->{name}") for e, name in members(t, {})]
        head = ""
        tail = "tt_order(0, op)"
    cmp = head + " ".join(
        f"if (!tt_eq_{mangle(e)}(&{x}, &{y})) return tt_cmp_{mangle(e)}(&{x}, &{y}, op);" for e, x, y in pairs
    )
    return [f"{compare_head(t)} {{ {cmp} return {tail}; }}"]


def compare_head(t: Type) -> str:
    return f"static bool tt_cmp_{mangle(t)}({ctype(t)} *a, {ctype(t)} *b, tt_op op)"


def contained(t: Type) -> list[Type]:
    if isinstance(t, DictT):
        return list(dict_fields(t).values())
    return [ListT(t.elem)] if isinstance(t, SetT) else components(t)


@dataclass
class Containers:
    lists: list[ListT]
    dicts: list[DictT]
    sets: list[SetT]
    opts: list[OptT]
    tuples: list[TupleT]


def collect_containers(prog: Program, bodies: list[Body]) -> Containers:
    seen: dict[Type, None] = {}

    def add(t: Type) -> None:
        if t in seen:
            return
        for inner in contained(t):
            add(inner)
        seen[t] = None

    for c in prog.classes.values():
        for t in c.fields.values():
            add(t)
    for body in bodies:
        for decl in body.locals:
            add(decl.ty)
    return Containers(
        [t for t in seen if isinstance(t, ListT)],
        [t for t in seen if isinstance(t, DictT)],
        [t for t in seen if isinstance(t, SetT)],
        [t for t in seen if isinstance(t, OptT)],
        [t for t in seen if isinstance(t, TupleT)],
    )


def duplicate(t: Type, item: str) -> str:
    return item if is_copy(t) else f"tt_copy_{mangle(t)}(&{item})"


def live_entry(gone: str, i: str) -> str:
    return f"(!({gone})->len || !({gone})->data[{i}])"


def passed(t: Type, name: str) -> tuple[str, str]:
    return (f"{ctype(t)} {name}", f"&{name}") if is_copy(t) else (f"{ctype(t)} *{name}", name)


def python_hash(t: Type, value: str, out: str, depth: int = 0) -> str:
    if t == INT:
        return f"{out} = tt_pyhash_int({value});"
    if t == BOOL:
        return f"{out} = {value};"
    if t == STR:
        return f"{out} = (int64_t)tt_hash_str(&{value});"
    assert isinstance(t, TupleT)
    acc, lane = f"acc{depth}", f"lane{depth}"
    lanes = " ".join(
        f"{{ int64_t {lane}; {python_hash(e, f'{value}.f{i}', lane, depth + 1)} "
        f"{acc} += (uint64_t){lane} * 14029467366897019727ULL; {acc} = ({acc} << 31) | ({acc} >> 33); "
        f"{acc} *= 11400714785074694791ULL; }}"
        for i, e in enumerate(t.elems)
    )
    return (
        f"{{ uint64_t {acc} = 2870177450012600261ULL; {lanes} "
        f"{acc} += {len(t.elems)}ULL ^ (2870177450012600261ULL ^ 3527539ULL); "
        f"{out} = {acc} == UINT64_MAX ? 1546275796 : (int64_t){acc}; }}"
    )


def key_functions(t: TupleT) -> list[str]:
    m, ct = mangle(t), ctype(t)
    karg, kptr = passed(t, "k")
    return [
        f"static uint64_t tt_hash_{m}({ct} *k) {{ int64_t h; {python_hash(t, '(*k)', 'h')} "
        "return tt_mix((uint64_t)h); }",
        f"static void tt_key_error_{m}({karg}, int line) {{ if (tt_unwinding) return; "
        f"{raise_shown('TT_KEY_ERROR', repr_item(t, kptr), 'tt_raised.key = TT_TUPLE_KEY;')} }}",
    ]


def tuple_functions(t: TupleT) -> list[str]:
    m, ct = mangle(t), ctype(t)
    owned = [(i, e) for i, e in enumerate(t.elems) if not is_copy(e)]
    defs: list[str] = []
    if owned:
        drops = " ".join(drop(e, f"&p->f{i}") for i, e in owned)
        copies = " ".join(f"r.f{i} = tt_copy_{mangle(e)}(&p->f{i});" for i, e in owned)
        defs += [
            f"static void tt_drop_{m}({ct} *p) {{ {drops} }}",
            f"static {ct} tt_copy_{m}({ct} *p) {{ {ct} r = *p; {copies} return r; }}",
        ]
    if printable(t):
        items = ' tt_out_text(", "); '.join(repr_item(e, f"&p->f{i}") for i, e in enumerate(t.elems))
        tail = 'tt_out_text(",)");' if len(t.elems) == 1 else "tt_out_char(')');"
        defs.append(f"static void tt_repr_{m}({ct} *p) {{ tt_out_char('('); {items} {tail} }}")
    if t == PARTED:
        defs += partition_functions(ct)
    return defs + (key_functions(t) if hashable(t) else [])


def struct_order(prog: Program, roots: list[Type]) -> list[Type]:
    order: list[Type] = []
    seen: set[Type] = set()

    def visit(t: Type) -> None:
        if not isinstance(t, ClassT | DictT | SetT | OptT | TupleT) or t in seen:
            return
        seen.add(t)
        for dep in prog.classes[t.name].fields.values() if isinstance(t, ClassT) else embedded(t):
            visit(dep)
        order.append(t)

    for t in roots:
        visit(t)
    return order


def struct_def(prog: Program, t: Type) -> str:
    if isinstance(t, ClassT):
        fields = " ".join(f"{ctype(ft)} f_{fn};" for fn, ft in prog.classes[t.name].fields.items())
        return f"struct {ctype(t)} {{ {fields or 'char unused;'} }};"
    if isinstance(t, DictT):
        return (
            f"struct {ctype(t)} {{ {' '.join(f'{ctype(ft)} {name};' for name, ft in dict_fields(t).items())} "
            "int64_t *slots; int64_t nslots; int64_t used; };"
        )
    if isinstance(t, SetT):
        return (
            f"struct {ctype(t)} {{ {ctype(ListT(t.elem))} keys; int64_t *hashes; uint8_t *live; "
            "int64_t fill, used, finger; };"
        )
    if isinstance(t, OptT):
        return f"struct {ctype(t)} {{ bool has; {ctype(t.inner)} val; }};"
    assert isinstance(t, TupleT)
    fields = " ".join(f"{ctype(e)} f{i};" for i, e in enumerate(t.elems))
    return f"struct {ctype(t)} {{ {fields} }};"


def opt_functions(t: OptT) -> list[str]:
    m, ct = mangle(t), ctype(t)
    arg = f"{ct} *o"
    defs: list[str] = []
    if not is_copy(t):
        defs += [
            f"static void tt_drop_{m}({arg}) {{ if (o->has) {drop(t.inner, '&o->val')} }}",
            f"static {ct} tt_copy_{m}({arg}) {{ {ct} r = *o; "
            f"if (o->has) r.val = tt_copy_{mangle(t.inner)}(&o->val); return r; }}",
        ]
    if printable(t):
        none = 'if (!o->has) tt_out_text("None"); else'
        defs += [
            f"static void tt_{name}_{m}({arg}) {{ {none} {{ {item(t.inner, '&o->val')} }} }}"
            for name, item in (("print", str_item), ("repr", repr_item))
        ]
    return defs


EXCEPTION_FUNCTIONS = [
    "static tt_str tt_exception_str(tt_exception *e) { "
    'return e->key == TT_NO_ARGS ? tt_str_new("", 0) : tt_copy_str(&e->text); }',
    "static void tt_print_exception(tt_exception *e) { if (e->key != TT_NO_ARGS) tt_print_str(&e->text); }",
    "static void tt_reraise(tt_exception *e) { tt_raise_str(e->error, e->text, e->line); tt_raised.key = e->key; "
    "tt_raised.key_int = e->key_int; if (e->key == TT_STR_KEY) tt_keep(&tt_raised.key_str, e->key_str, e->line); }",
]


def exception_functions(bodies: list[Body]) -> list[str]:
    return EXCEPTION_FUNCTIONS if any(d.ty == EXCEPTION for body in bodies for d in body.locals) else []


def class_functions(prog: Program) -> list[str]:
    defs: list[str] = []
    for name in prog.class_order:
        c = prog.classes[name]
        ct = f"tt_C_{name}"
        owned = [(fn, ft) for fn, ft in c.fields.items() if not is_copy(ft)]
        drops = " ".join(drop(ft, f"&p->f_{fn}") for fn, ft in owned)
        copies = " ".join(f"r.f_{fn} = tt_copy_{mangle(ft)}(&p->f_{fn});" for fn, ft in owned)
        defs.append(f"static void tt_drop_C_{name}({ct} *p) {{ (void)p; {drops} }}")
        defs.append(f"static {ct} tt_copy_C_{name}({ct} *p) {{ {ct} r = *p; {copies} return r; }}")
        shown = ' tt_out_text(", "); '.join(
            f'tt_out_text("{fn}="); {repr_item(ft, f"&p->f_{fn}")}' for fn, ft in c.fields.items()
        )
        defs.append(
            f"static void tt_repr_C_{name}({ct} *p) {{ (void)p; tt_out_text(\"{name}(\"); {shown} tt_out_char(')'); }}"
        )
    return defs
