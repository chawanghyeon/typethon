import re
import sys
import unicodedata
from collections.abc import Iterator
from functools import cache
from operator import gt

FINAL_SIGMA = bytes(b == 0xC2 for b in range(256))


def blocks(size: int) -> Iterator[str]:
    for start in range(0, sys.maxunicode + 1, size):
        yield "".join(map(chr, range(start, min(start + size, sys.maxunicode + 1))))


def runs(flags: bytes) -> tuple[tuple[int, int], ...]:
    return tuple((m.start(), m.end() - 1) for m in re.finditer(rb"\x01+", flags))


@cache
def ranges(prop: str) -> tuple[tuple[int, int], ...]:
    return runs(bytes(map(getattr(str, prop), map(chr, range(sys.maxunicode + 1)))))


def final_sigmas(prefix: str, chars: str) -> bytes:
    lowered = (prefix + ("\u03a3\x00" + prefix).join(chars) + "\u03a3\x00").lower()
    marks = "".join(re.findall("[\u03c3\u03c2](?=\x00)", lowered))
    return marks.encode("utf-16-le")[::2].translate(FINAL_SIGMA)


def lowers_final_sigma(prefix: str) -> bytes:
    return b"".join(final_sigmas(prefix, chars) for chars in blocks(4096))


@cache
def case_ranges() -> tuple[tuple[tuple[int, int], ...], tuple[tuple[int, int], ...]]:
    cased = lowers_final_sigma("")
    return runs(cased), runs(bytes(map(gt, lowers_final_sigma("A"), cased)))


@cache
def decimal_zeros() -> tuple[int, ...]:
    digits = (c for lo, hi in ranges("isdecimal") for c in range(lo, hi + 1))
    return tuple(c for c in digits if unicodedata.decimal(chr(c)) == 0)


def table(name: str, values: list[int]) -> str:
    body = ", ".join(str(v) for v in values)
    return f"static const uint32_t {name}[{len(values)}] = {{{body}}};"


def predicate(prop: str) -> str:
    flat = [v for pair in ranges(prop) for v in pair]
    return "\n".join(
        [
            table(f"tt_{prop}_ranges", flat),
            f"static bool tt_str_{prop}(tt_str *s) {{ if (s->len == 0) return false; int64_t b = 0, w; "
            f"while (b < s->len) {{ if (!tt_in_ranges(tt_char_at(s, b, &w), tt_{prop}_ranges, {len(flat) // 2})) "
            "return false; b += w; } return true; }",
        ]
    )


def to_int() -> str:
    zeros = list(decimal_zeros())
    return "\n".join(
        [
            table("tt_decimal_zeros", zeros),
            f"static int tt_decimal(uint32_t c) {{ int64_t lo = 0, hi = {len(zeros)}; while (lo < hi) {{ "
            "int64_t mid = (lo + hi) / 2; if (tt_decimal_zeros[mid] <= c) lo = mid + 1; else hi = mid; } "
            "return lo && c - tt_decimal_zeros[lo - 1] < 10 ? (int)(c - tt_decimal_zeros[lo - 1]) : -1; }",
            "static void tt_bad_literal(tt_str *s, int line) { "
            "tt_raise_repr(TT_VALUE_ERROR, TT_INT_LITERAL, s, 200, line); }",
            "static int64_t tt_str_to_int(tt_str *s, int line) { int64_t b = tt_skip(s, 0, true), e = s->len, w; "
            "while (e > b) { int64_t p = e - 1; while (p > b && tt_is_continuation((unsigned char)s->ptr[p])) p--; "
            "if (!tt_is_space(tt_char_at(s, p, &w))) break; e = p; } "
            "bool neg = false; if (b < e && (s->ptr[b] == '+' || s->ptr[b] == '-')) { neg = s->ptr[b] == '-'; b++; } "
            "uint64_t limit = neg ? 9223372036854775808ULL : 9223372036854775807ULL, v = 0; bool digit = false; "
            "for (; b < e; b += w) { uint32_t c = tt_char_at(s, b, &w); "
            "if (c == '_' && digit && b + 1 < e) { digit = false; continue; } int d = tt_decimal(c); "
            "if (d < 0) { tt_bad_literal(s, line); return 0; } "
            "if (v > (limit - (uint64_t)d) / 10) { tt_too_big(line); return 0; } "
            "v = v * 10 + (uint64_t)d; digit = true; } "
            "if (!digit) { tt_bad_literal(s, line); return 0; } "
            "return neg ? (int64_t)(0 - v) : (int64_t)v; }",
        ]
    )


REPR_STR = r"""static void tt_repr_char(uint32_t c, char quote) {
    if (c == '\\' || c == (uint32_t)quote) { tt_out_char('\\'); tt_out_char((int)c); }
    else if (c == '\n') tt_out_text("\\n");
    else if (c == '\r') tt_out_text("\\r");
    else if (c == '\t') tt_out_text("\\t");
    else if (c < 0x20 || c == 0x7f) tt_out_format("\\x%02x", (unsigned)c);
    else if (c < 0x7f) tt_out_char((int)c);
    else if (!tt_in_ranges(c, tt_isprintable_ranges, NPRINTABLE)) {
        if (c <= 0xff) tt_out_format("\\x%02x", (unsigned)c);
        else if (c <= 0xffff) tt_out_format("\\u%04x", (unsigned)c);
        else tt_out_format("\\U%08x", (unsigned)c);
    }
}

static void tt_repr_str(tt_str *s) {
    bool single = false, dbl = false;
    for (int64_t i = 0; i < s->len; i++) { single |= s->ptr[i] == '\''; dbl |= s->ptr[i] == '"'; }
    char quote = single && !dbl ? '"' : '\'';
    tt_out_char(quote);
    int64_t b = 0, w;
    while (b < s->len) {
        uint32_t c = tt_char_at(s, b, &w);
        bool printable = c > 0x7f && tt_in_ranges(c, tt_isprintable_ranges, NPRINTABLE);
        if (printable) tt_out_put(s->ptr + b, (size_t)w);
        else tt_repr_char(c, quote);
        b += w;
    }
    tt_out_char(quote);
}

static void tt_raise_repr(tt_error error, const char *msg, tt_str *s, int64_t limit, int line) {
    tt_text text = {0};
    tt_out_into = &text;
    tt_out_text(msg);
    size_t end = text.len;
    tt_repr_str(s);
    tt_out_into = NULL;
    for (int64_t n = 0; end < text.len && (n < limit || tt_is_continuation((unsigned char)text.ptr[end])); end++)
        n += !tt_is_continuation((unsigned char)text.ptr[end]);
    tt_raise_str(error, tt_str_view(text.ptr, (int64_t)end), line);
    tt_free(text.ptr);
}

static void tt_key_error_str(tt_str *k, int line) {
    if (tt_unwinding) return;
    tt_raise_repr(TT_KEY_ERROR, "", k, INT64_MAX, line);
    tt_raised.key = TT_STR_KEY;
    tt_keep(&tt_raised.key_str, *k, line);
}"""


def repr_str() -> str:
    flat = [v for pair in ranges("isprintable") for v in pair]
    return table("tt_isprintable_ranges", flat) + "\n" + REPR_STR.replace("NPRINTABLE", str(len(flat) // 2))


@cache
def case_changes(kind: str) -> tuple[tuple[int, str], ...]:
    changed = (c for chars in blocks(64) if getattr(chars, kind)() != chars for c in chars)
    return tuple((ord(c), getattr(c, kind)()) for c in changed if getattr(c, kind)() != c)


def c_bytes(text: str) -> str:
    return "".join(f"\\x{b:02x}" for b in text.encode())


def case_table(kind: str) -> str:
    changes = case_changes(kind)
    spans: list[int] = []
    pool = ""
    for _, mapped in changes:
        spans.append(len(pool.encode()) << 8 | len(mapped.encode()))
        pool += mapped
    return "\n".join(
        [
            table(f"tt_{kind}_keys", [c for c, _ in changes]),
            table(f"tt_{kind}_spans", spans),
            f'static const char tt_{kind}_pool[] = "{c_bytes(pool)}";',
            f"static tt_str tt_str_{kind}(tt_str *s) {{ return tt_recase(s, tt_{kind}_keys, tt_{kind}_spans, "
            f"tt_{kind}_pool, {len(changes)}, {'true' if kind == 'lower' else 'false'}); }}",
        ]
    )


RECASE = r"""static bool tt_cased_near(tt_str *s, int64_t b, int step) {
    int64_t w;
    while (step < 0 ? b > 0 : b < s->len) {
        if (step < 0) { do b--; while (b > 0 && tt_is_continuation((unsigned char)s->ptr[b])); }
        uint32_t c = tt_char_at(s, b, &w);
        if (step > 0) b += w;
        if (!tt_in_ranges(c, tt_case_ignorable_ranges, NIGNORABLE)) return tt_in_ranges(c, tt_cased_ranges, NCASED);
    }
    return false;
}

static const char *tt_mapped(uint32_t c, tt_str *s, int64_t b, int64_t w, const uint32_t *keys, const uint32_t *spans,
                             const char *pool, int64_t n, bool lower, int64_t *len) {
    if (lower && c == 0x3a3) {
        *len = 2;
        return tt_cased_near(s, b, -1) && !tt_cased_near(s, b + w, 1) ? "\xcf\x82" : "\xcf\x83";
    }
    int64_t lo = 0, hi = n;
    while (lo < hi) { int64_t mid = (lo + hi) / 2; if (keys[mid] < c) lo = mid + 1; else hi = mid; }
    if (lo < n && keys[lo] == c) { *len = spans[lo] & 0xff; return pool + (spans[lo] >> 8); }
    *len = w;
    return s->ptr + b;
}

static tt_str tt_recase(tt_str *s, const uint32_t *keys, const uint32_t *spans, const char *pool, int64_t n,
                        bool lower) {
    int64_t total = 0, chars = 0, w, len;
    for (int64_t b = 0; b < s->len; b += w) {
        const char *src = tt_mapped(tt_char_at(s, b, &w), s, b, w, keys, spans, pool, n, lower, &len);
        total = tt_size(total, 1, len);
        chars += tt_count_chars(src, len);
    }
    tt_str r = tt_str_alloc(total, chars);
    int64_t at = 0;
    for (int64_t b = 0; b < s->len; b += w) {
        const char *src = tt_mapped(tt_char_at(s, b, &w), s, b, w, keys, spans, pool, n, lower, &len);
        at = tt_put(r.ptr, at, src, len);
    }
    return r;
}"""


def recase() -> str:
    cased_ranges, ignorable_ranges = case_ranges()
    cased = [v for pair in cased_ranges for v in pair]
    ignorable = [v for pair in ignorable_ranges for v in pair]
    body = RECASE.replace("NIGNORABLE", str(len(ignorable) // 2)).replace("NCASED", str(len(cased) // 2))
    return "\n".join([table("tt_cased_ranges", cased), table("tt_case_ignorable_ranges", ignorable), body])


CASES = {"upper", "lower"}


def space() -> str:
    ascii_bits = sum(1 << c for c in range(128) if chr(c).isspace())
    low, high = ascii_bits & (2**64 - 1), ascii_bits >> 64
    n = len(ranges("isspace"))
    return "\n".join(
        [
            predicate("isspace"),
            f"static bool tt_is_space(uint32_t c) {{ if (c < 64) return (UINT64_C({low}) >> c) & 1; "
            f"if (c < 128) return (UINT64_C({high}) >> (c - 64)) & 1; "
            f"return tt_in_ranges(c, tt_isspace_ranges, {n}); }}",
        ]
    )


def definitions(uses: set[str]) -> list[str]:
    out = [space(), *(predicate(prop) for prop in sorted(uses - {"int", "repr", "isspace", *CASES}))]
    if uses & CASES:
        out += [recase(), *(case_table(kind) for kind in sorted(uses & CASES))]
    if uses & {"int", "repr"}:
        out.append(repr_str())
    if "int" in uses:
        out.append(to_int())
    return out
