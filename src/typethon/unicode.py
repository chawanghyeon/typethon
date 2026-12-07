import re
import sys
import unicodedata
from collections.abc import Iterator
from functools import cache
from importlib.resources import files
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
    return table("tt_decimal_zeros", list(decimal_zeros()))


def repr_str() -> str:
    flat = [v for pair in ranges("isprintable") for v in pair]
    return table("tt_isprintable_ranges", flat)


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
        ]
    )


def recase() -> str:
    cased_ranges, ignorable_ranges = case_ranges()
    cased = [v for pair in cased_ranges for v in pair]
    ignorable = [v for pair in ignorable_ranges for v in pair]
    return "\n".join([table("tt_cased_ranges", cased), table("tt_case_ignorable_ranges", ignorable)])


CASES = {"upper", "lower"}
CODE = "unicode.h"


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
    cases = sorted(uses & CASES)
    out = [space(), *(predicate(prop) for prop in sorted(uses - {"int", "repr", "isspace", *CASES}))]
    groups = [kind.upper() for kind in cases]
    if cases:
        out += [recase(), *map(case_table, cases)]
        groups.append("CASE")
    if uses & {"int", "repr"}:
        out.append(repr_str())
        groups.append("REPR")
    if "int" in uses:
        out.append(to_int())
        groups.append("INT")
    return [*out, *(f"#define TT_UNICODE_{group}" for group in groups), files("typethon").joinpath(CODE).read_text()]
