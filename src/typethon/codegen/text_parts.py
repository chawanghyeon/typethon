from typethon.middle.types import BYTES, STR, TupleT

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
    "static tt_L_str tt_str_splitlines(tt_str *s, bool keep) { "
    "tt_L_str r = tt_new_L_str(0); int64_t start = 0, b = 0, w; "
    "while (b < s->len) { uint32_t c = tt_char_at(s, b, &w); b += w; if (!tt_line_break(c)) continue; "
    "int64_t end = b - w; if (c == '\\r' && b < s->len && s->ptr[b] == '\\n') b++; "
    "tt_push_L_str(&r, tt_str_new(s->ptr + start, (keep ? b : end) - start)); start = b; } "
    "if (start < s->len) tt_push_L_str(&r, tt_str_new(s->ptr + start, s->len - start)); return r; }",
]
BYTES_LIST_DEFS = [
    f"static tt_L_bytes tt_bytes_{name}(tt_bytes *s, tt_bytes *sep, int64_t limit, int line) {{ "
    f"tt_bytes_parts p = tt_bytes_{name}_parts(s, sep, limit, line); return (tt_L_bytes){{p.data, p.len, p.cap}}; }}"
    for name in ("split", "rsplit")
] + [
    "static tt_L_bytes tt_bytes_splitlines(tt_bytes *s, bool keep) { "
    "tt_bytes_parts p = tt_bytes_lines_parts(s, keep); return (tt_L_bytes){p.data, p.len, p.cap}; }",
    "static tt_L_bytes tt_file_readlines_bytes(tt_file *f, int line) { tt_L_bytes r = tt_new_L_bytes(0); "
    "for (;;) { tt_bytes b = tt_file_readline(f, line); "
    "if (tt_unwinding) { tt_drop_L_bytes(&r); return (tt_L_bytes){0}; } "
    "if (b.len == 0) { tt_drop_bytes(&b); return r; } tt_push_L_bytes(&r, b); } }",
]
FILE_LIST_DEFS = [
    "static tt_L_str tt_file_readlines(tt_file *f, int line) { tt_L_str r = tt_new_L_str(0); "
    "for (;;) { tt_str s = tt_file_readline(f, line); "
    "if (tt_unwinding) { tt_drop_L_str(&r); return (tt_L_str){0}; } "
    "if (s.len == 0) { tt_drop_str(&s); return r; } tt_push_L_str(&r, s); } }",
]
PARTED = {TupleT((t, t, t)): t for t in (STR, BYTES)}


def partition_functions(ct: str, text: str) -> list[str]:
    new = f"{text}_new"
    empty, whole = f'{new}("", 0)', f"{new}(s->ptr, s->len)"
    return [
        f"static {ct} {text}_{name}({text} *s, {text} *sep, int line) {{ {ct} r = {{0}}; {EMPTY_SEPARATOR}"
        f"int64_t k = {find}; if (k < 0) return ({ct}){{{missing}}}; "
        f"return ({ct}){{{new}(s->ptr, k), {new}(sep->ptr, sep->len), "
        f"{new}(s->ptr + k + sep->len, s->len - k - sep->len)}}; }}"
        for name, find, missing in (
            ("partition", "tt_str_find_from(s, sep, 0)", f"{whole}, {empty}, {empty}"),
            ("rpartition", "tt_str_rfind(s, sep)", f"{empty}, {empty}, {whole}"),
        )
    ]
