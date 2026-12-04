import sys
import unicodedata
from functools import cache


@cache
def ranges(prop: str) -> tuple[tuple[int, int], ...]:
    test = getattr(str, prop)
    out: list[tuple[int, int]] = []
    start = -1
    for c in range(sys.maxunicode + 2):
        inside = c <= sys.maxunicode and test(chr(c))
        if inside and start < 0:
            start = c
        elif not inside and start >= 0:
            out.append((start, c - 1))
            start = -1
    return tuple(out)


@cache
def decimal_zeros() -> tuple[int, ...]:
    return tuple(c for c in range(sys.maxunicode + 1) if unicodedata.decimal(chr(c), -1) == 0)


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
            "static int64_t tt_str_to_int(tt_str *s, int line) { int64_t b = tt_skip(s, 0, true), e = s->len, w; "
            "while (e > b) { int64_t p = e - 1; while (p > b && ((unsigned char)s->ptr[p] & 0xC0) == 0x80) p--; "
            "if (!tt_is_space(tt_char_at(s, p, &w))) break; e = p; } "
            "bool neg = false; if (b < e && (s->ptr[b] == '+' || s->ptr[b] == '-')) { neg = s->ptr[b] == '-'; b++; } "
            "uint64_t limit = neg ? 9223372036854775808ULL : 9223372036854775807ULL, v = 0; bool digit = false; "
            "for (; b < e; b += w) { uint32_t c = tt_char_at(s, b, &w); "
            "if (c == '_' && digit && b + 1 < e) { digit = false; continue; } int d = tt_decimal(c); "
            'if (d < 0) tt_panic("invalid literal for int() with base 10", line); '
            'if (v > (limit - (uint64_t)d) / 10) tt_panic("int() result does not fit in 64 bits", line); '
            "v = v * 10 + (uint64_t)d; digit = true; } "
            'if (!digit) tt_panic("invalid literal for int() with base 10", line); '
            "return neg ? (int64_t)(0 - v) : (int64_t)v; }",
        ]
    )


def definitions(uses: set[str]) -> list[str]:
    out = [predicate(prop) for prop in sorted(uses - {"int"})]
    if "int" in uses:
        out.append(to_int())
    return out
