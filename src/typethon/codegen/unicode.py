import re
import sys
import unicodedata
from collections.abc import Callable, Iterable, Iterator
from functools import cache
from operator import gt, or_

from typethon.codegen.headers import UNICODE, header

FINAL_SIGMA = bytes(b == 0xC2 for b in range(256))


def blocks(size: int) -> Iterator[str]:
    for start in range(0, sys.maxunicode + 1, size):
        yield "".join(map(chr, range(start, min(start + size, sys.maxunicode + 1))))


def runs(flags: bytes) -> tuple[tuple[int, int], ...]:
    return tuple((m.start(), m.end() - 1) for m in re.finditer(rb"\x01+", flags))


def scan(test: Callable[[str], bool]) -> bytes:
    return bytes(map(test, map(chr, range(sys.maxunicode + 1))))


def continues() -> bytes:
    return bytes(map(str.isidentifier, map("a".__add__, map(chr, range(sys.maxunicode + 1)))))


DERIVED: dict[str, Callable[[], bytes]] = {
    "title": lambda: bytes(map(gt, flags("istitle"), flags("isupper"))),
    "cased": lambda: bytes(map(or_, map(or_, flags("islower"), flags("isupper")), flags("title"))),
    "xid_start": lambda: flags("isidentifier"),
    "xid_continue": continues,
}


def flags(prop: str) -> bytes:
    return DERIVED[prop]() if prop in DERIVED else scan(getattr(str, prop))


@cache
def ranges(prop: str) -> tuple[tuple[int, int], ...]:
    return runs(flags(prop))


def final_sigmas(prefix: str, chars: str) -> bytes:
    lowered = (prefix + ("\u03a3\x00" + prefix).join(chars) + "\u03a3\x00").lower()
    marks = "".join(re.findall("[\u03c3\u03c2](?=\x00)", lowered))
    return marks.encode("utf-16-le")[::2].translate(FINAL_SIGMA)


def lowers_final_sigma(prefix: str) -> bytes:
    return b"".join(final_sigmas(prefix, chars) for chars in blocks(4096))


@cache
def ignorable_ranges() -> tuple[tuple[int, int], ...]:
    return runs(bytes(map(gt, lowers_final_sigma("A"), lowers_final_sigma(""))))


@cache
def decimal_zeros() -> tuple[int, ...]:
    digits = (c for lo, hi in ranges("isdecimal") for c in range(lo, hi + 1))
    return tuple(c for c in digits if unicodedata.decimal(chr(c)) == 0)


def table(name: str, values: Iterable[int]) -> str:
    shown = [str(v) for v in values]
    return f"static const uint32_t {name}[{len(shown)}] = {{{', '.join(shown)}}};"


@cache
def char_test(prop: str) -> tuple[str, ...]:
    flat = [v for pair in ranges(prop) for v in pair]
    ascii_bits = sum(1 << c for lo, hi in ranges(prop) for c in range(lo, min(hi, 127) + 1))
    low, high = ascii_bits & (2**64 - 1), ascii_bits >> 64
    test = CHAR_TESTS.get(prop, f"tt_char_{prop}")
    return (
        table(f"tt_{prop}_ranges", flat),
        f"static bool {test}(uint32_t c) {{ if (c < 64) return (UINT64_C({low}) >> c) & 1; "
        f"if (c < 128) return (UINT64_C({high}) >> (c - 64)) & 1; "
        f"return tt_in_ranges(c, tt_{prop}_ranges, {len(flat) // 2}); }}",
    )


@cache
def predicate(prop: str) -> str:
    test = CHAR_TESTS.get(prop, f"tt_char_{prop}")
    return "\n".join(
        [
            *char_test(prop),
            f"static bool tt_str_{prop}(tt_str *s) {{ if (s->len == 0) return false; int64_t b = 0, w; "
            f"while (b < s->len) {{ if (!{test}(tt_char_at(s, b, &w))) return false; b += w; }} return true; }}",
        ]
    )


@cache
def decimal_digits() -> str:
    return table("tt_decimal_zeros", list(decimal_zeros()))


@cache
def repr_str() -> str:
    flat = [v for pair in ranges("isprintable") for v in pair]
    return table("tt_isprintable_ranges", flat)


@cache
def case_changes(kind: str) -> tuple[tuple[int, str], ...]:
    one = getattr(str, kind)
    changed = (c for chars in blocks(64) if "".join(map(one, chars)) != chars for c in chars)
    return tuple((ord(c), one(c)) for c in changed if one(c) != c)


def letter_table(name: str, changes: Iterable[tuple[int, int]]) -> str:
    spans = [[0, 0, 1, 0]]
    for code, other in changes:
        first, last, step, by = spans[-1]
        gap = code - last
        if by == other - code and (gap == step or (gap == 2 and first == last)):
            spans[-1] = [first, code, gap, by]
        else:
            spans.append([code, code, 1, other - code])
    return table(name, [value % 2**32 for span in spans for value in span])


def c_bytes(text: str) -> str:
    return "".join(f"\\x{b:02x}" for b in text.encode())


@cache
def case_table(kind: str) -> str:
    changes = case_changes(kind)
    spans: list[int] = []
    pool = ""
    for _, mapped in changes:
        spans.append(len(pool.encode()) << 8 | len(mapped.encode()))
        pool += mapped
    single = dict(changes)
    ascii_map = [ord(single.get(c, chr(c))) for c in range(128)]
    return "\n".join(
        [
            table(f"tt_{kind}_keys", [c for c, _ in changes]),
            table(f"tt_{kind}_spans", spans),
            f'static const char tt_{kind}_pool[] = "{c_bytes(pool)}";',
            f"static const char tt_{kind}_ascii[128] = {{{', '.join(map(str, ascii_map))}}};",
        ]
    )


@cache
def recase() -> str:
    cased = [v for pair in ranges("cased") for v in pair]
    ignorable = [v for pair in ignorable_ranges() for v in pair]
    return "\n".join([table("tt_cased_ranges", cased), table("tt_case_ignorable_ranges", ignorable)])


CASE_MAPS = {
    "upper": ("upper",),
    "lower": ("lower",),
    "swapcase": ("swapcase",),
    "casefold": ("casefold",),
    "title": ("title", "lower"),
    "capitalize": ("title", "lower"),
}
CASED_TESTS = {"islower", "isupper", "istitle"}
RANGE_PROPS = {"isalpha", "isdigit", "isdecimal", "isalnum", "isnumeric"}
IDENTIFIER_TESTS = ("xid_start", "xid_continue")
METHOD_GROUPS = {*CASED_TESTS, "isidentifier", "isprintable"}
CHAR_TESTS = {"isspace": "tt_is_space"}


def case_definitions(cases: list[str]) -> tuple[list[str], list[str]]:
    maps = sorted({m for c in cases for m in CASE_MAPS[c]})
    return [recase(), *map(case_table, maps)], ["CASE", *(f"MAP_{m.upper()}" for m in maps)]


def char_tests(props: tuple[str, ...]) -> list[str]:
    return [line for prop in props for line in char_test(prop)]


def definitions(uses: set[str]) -> list[str]:
    cases = sorted(uses & CASE_MAPS.keys())
    out = [predicate("isspace"), repr_str(), decimal_digits(), *map(predicate, sorted(uses & RANGE_PROPS))]
    groups = [method.upper() for method in sorted(uses & (CASE_MAPS.keys() | METHOD_GROUPS))]
    if cases:
        defs, more = case_definitions(cases)
        out += defs
        groups += more
    if uses & CASED_TESTS:
        out += char_tests(("isupper", "islower", "title"))
        groups.append("CASED")
    if "isidentifier" in uses:
        out += char_tests(IDENTIFIER_TESTS)
    if "int" in uses:
        groups.append("INT")
    return [*out, *(f"#define TT_UNICODE_{group}" for group in groups), header(UNICODE)]
