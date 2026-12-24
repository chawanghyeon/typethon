import sys
import unicodedata
from functools import cache
from itertools import groupby
from typing import Literal

from typethon.codegen.unicode import table

CHARS = range(sys.maxunicode + 1)
LONGEST_CODE = 4
SYLLABLE = "HANGUL SYLLABLE "
Kind = tuple[str, str, str, int, int]


Form = Literal["NFC", "NFD", "NFKC", "NFKD"]


def kind_of(code: int) -> Kind:
    c = chr(code)
    return (
        unicodedata.category(c),
        unicodedata.bidirectional(c),
        unicodedata.east_asian_width(c),
        unicodedata.combining(c),
        unicodedata.mirrored(c),
    )


def letters(code: str) -> int:
    assert len(code) <= LONGEST_CODE
    return int.from_bytes(code.encode(), "big")


@cache
def properties() -> tuple[str, ...]:
    kinds: dict[Kind, int] = {}
    starts: list[int] = []
    rows: list[int] = []
    for kind, run in groupby(CHARS, kind_of):
        starts.append(next(run))
        rows.append(kinds.setdefault(kind, len(kinds)))
    return (
        table("tt_ucd_starts", starts),
        table("tt_ucd_kinds", rows),
        table("tt_ucd_categories", [letters(kind[0]) for kind in kinds]),
        table("tt_ucd_directions", [letters(kind[1]) for kind in kinds]),
        table("tt_ucd_widths", [letters(kind[2]) for kind in kinds]),
        table("tt_ucd_classes", [kind[3] for kind in kinds]),
        table("tt_ucd_mirrors", [kind[4] for kind in kinds]),
    )


@cache
def numbers() -> tuple[str, ...]:
    values = [(code, value) for code in CHARS if (value := unicodedata.numeric(chr(code), None)) is not None]
    codes = [code for code, _ in values]
    numerics = ", ".join(repr(value) for _, value in values)
    return (
        table("tt_ucd_number_keys", codes),
        table("tt_ucd_decimals", [unicodedata.decimal(chr(code), -1) + 1 for code in codes]),
        table("tt_ucd_digits", [unicodedata.digit(chr(code), -1) + 1 for code in codes]),
        f"static const double tt_ucd_numerics[{len(values)}] = {{{numerics}}};",
    )


def numbered_prefix(code: int, name: str) -> str | None:
    prefix = name.removesuffix(f"{code:X}")
    return prefix if prefix != name and prefix.endswith("-") else None


def numbered_rows(found: list[tuple[int, str]]) -> tuple[list[int], str]:
    rows: list[int] = []
    pool = ""
    for (prefix, _), run in groupby(enumerate(found), lambda item: (item[1][1], item[1][0] - item[0])):
        codes = [code for _, (code, _) in run]
        rows += [codes[0], codes[-1], len(pool), len(prefix)]
        pool += prefix
    return rows, pool


@cache
def names() -> tuple[str, ...]:
    plain: list[tuple[int, str]] = []
    numbered: list[tuple[int, str]] = []
    for code in CHARS:
        name = unicodedata.name(chr(code), "")
        prefix = numbered_prefix(code, name)
        if prefix is not None:
            numbered.append((code, prefix))
        elif name and not name.startswith(SYLLABLE):
            plain.append((code, name))
    starts = [0]
    for _, name in plain:
        starts.append(starts[-1] + len(name))
    rows, prefixes = numbered_rows(numbered)
    return (
        table("tt_ucd_numbered", rows),
        f'static const char tt_ucd_prefixes[] = "{prefixes}";',
        table("tt_ucd_name_keys", [code for code, _ in plain]),
        table("tt_ucd_name_starts", starts),
        table("tt_ucd_name_sorted", sorted(range(len(plain)), key=lambda i: plain[i][1])),
        f'static const char tt_ucd_name_text[] = "{"".join(name for _, name in plain)}";',
    )


def spread(code: int, form: Form) -> list[int]:
    c = chr(code)
    made = unicodedata.normalize(form, c)
    return [] if made == c else list(map(ord, made))


def composed_pair(code: int) -> tuple[int, int, int] | None:
    parts = unicodedata.decomposition(chr(code)).split()
    if len(parts) != 2 or parts[0].startswith("<") or unicodedata.normalize("NFC", chr(code)) != chr(code):
        return None
    return int(parts[0], 16), int(parts[1], 16), code


@cache
def normal_forms() -> tuple[str, ...]:
    rows: list[int] = []
    pool: list[int] = []
    pairs: list[tuple[int, int, int]] = []
    for code in CHARS:
        if not unicodedata.decomposition(chr(code)):
            continue
        rows.append(code)
        for form in ("NFD", "NFKD"):
            made = spread(code, form)
            rows.append(len(pool) << 8 | len(made))
            pool += made
        pair = composed_pair(code)
        pairs += [] if pair is None else [pair]
    return (
        table("tt_ucd_spreads", rows),
        table("tt_ucd_spread_codes", pool),
        table("tt_ucd_pairs", [part for pair in sorted(pairs) for part in pair]),
    )
