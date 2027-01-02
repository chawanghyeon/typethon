from typethon import borrow, inout, own

from _ucd_forms import APART, SPREADS
from _ucd_kinds import KINDS, NUMBERS, RUNS
from _ucd_names import ALIASES, NAMES, NUMBERED
from bisect import bisect_right

__all__ = [
    "bidirectional",
    "category",
    "combining",
    "decimal",
    "decomposition",
    "digit",
    "east_asian_width",
    "is_normalized",
    "lookup",
    "mirrored",
    "name",
    "normalize",
    "numeric",
    "unidata_version",
]

__lacks__ = {
    "UCD": "call the functions of `unicodedata` themselves",
    "ucd_3_2_0": "typethon has the newest Unicode tables only; call the functions of `unicodedata` themselves",
}

unidata_version = "16.0.0"
SYLLABLE = "HANGUL SYLLABLE "
FIRST_SYLLABLE = 0xAC00
SYLLABLES = 11172
LEADS: list[str] = "G GG N D DD R M B BB S SS  J JJ C K T P H".split(" ")
VOWELS: list[str] = "A AE YA YAE EO E YEO YE O WA WAE OE YO U WEO WE WI YU EU YI I".split(" ")
TAILS: list[str] = " G GG GS N NJ NH D L LG LM LB LS LT LP LH M B BS S SS NG J C K T P H".split(" ")


class Kind:
    def __init__(self, line: str) -> None:
        words = line.split(" ")
        self.category: str = words[0]
        self.bidirectional: str = "" if words[1] == "-" else words[1]
        self.width: str = words[2]
        self.combining: int = int(words[3])
        self.mirrored: int = int(words[4])


class Properties:
    def __init__(self) -> None:
        self.kinds: list[Kind] = [Kind(line) for line in KINDS.splitlines()]
        self.starts: list[int] = []
        self.rows: list[int] = []
        for run in RUNS.split():
            start, _, row = run.partition(":")
            self.starts.append(int(start, 16))
            self.rows.append(int(row))

    def of(self, code: int) -> borrow[Kind]:
        return self.kinds[self.rows[bisect_right(self.starts, code) - 1]]


class Number:
    def __init__(self, words: list[str]) -> None:
        self.decimal: int = int(words[1])
        self.digit: int = int(words[2])
        self.numeric: float = float(words[3])


class Spread:
    def __init__(self, line: str) -> None:
        mark, _, rest = line.partition("> ")
        self.is_whole: bool = rest == ""
        self.parts: list[int] = [int(word, 16) for word in (mark if self.is_whole else rest).split()]
        self.line: str = line


class Forms:
    def __init__(self) -> None:
        apart = {int(word, 16) for word in APART.split()}
        self.spreads: dict[int, Spread] = {}
        self.pairs: dict[tuple[int, int], int] = {}
        for line in SPREADS.splitlines():
            start, _, rest = line.partition(" ")
            code = int(start, 16)
            spread = Spread(rest)
            if spread.is_whole and len(spread.parts) == 2 and code not in apart:
                self.pairs[(spread.parts[0], spread.parts[1])] = code
            self.spreads[code] = spread

    def spread(self, code: int, is_wide: bool, into: inout[list[int]]) -> None:
        syllable = code - FIRST_SYLLABLE
        if 0 <= syllable < SYLLABLES:
            into.append(0x1100 + syllable // 588)
            into.append(0x1161 + syllable % 588 // 28)
            if syllable % 28 > 0:
                into.append(0x11A7 + syllable % 28)
            return
        found = self.spreads.get(code)
        if found is None or not (is_wide or found.is_whole):
            into.append(code)
            return
        for part in found.parts:
            self.spread(part, is_wide, into)

    def joined(self, first: int, second: int) -> int:
        if 0x1100 <= first < 0x1113 and 0x1161 <= second < 0x1176:
            return FIRST_SYLLABLE + ((first - 0x1100) * 21 + second - 0x1161) * 28
        syllable = first - FIRST_SYLLABLE
        if 0 <= syllable < SYLLABLES and syllable % 28 == 0 and 0x11A7 < second < 0x11C3:
            return first + second - 0x11A7
        return self.pairs.get((first, second), -1)


class Names:
    def __init__(self) -> None:
        self.codes: list[int] = []
        self.starts: list[int] = []
        code = 0
        at = 0
        for line in NAMES.splitlines():
            if line.startswith("="):
                code = int(line[1:], 16)
            else:
                self.codes.append(code)
                self.starts.append(at)
                code += 1
            at += len(line) + 1
        self.runs: list[tuple[int, int, str]] = []
        for line in NUMBERED.splitlines():
            first, last, prefix = line.split(" ", 2)
            self.runs.append((int(first, 16), int(last, 16), prefix))
        self.aliases: dict[str, str] = {}
        for line in ALIASES.splitlines():
            alias, _, letters = line.partition("=")
            self.aliases[alias] = "".join(chr(int(word, 16)) for word in letters.split())

    def name(self, code: int) -> str:
        row = bisect_right(self.codes, code) - 1
        if row >= 0 and self.codes[row] == code:
            start = self.starts[row]
            return NAMES[start : NAMES.index("\n", start)]
        for first, last, prefix in self.runs:
            if first <= code <= last:
                return f"{prefix}{code:X}"
        return ""

    def numbered(self, text: str) -> int:
        digits = text.rpartition("-")[2]
        if not 4 <= len(digits) <= 5 or not all(letter in "0123456789ABCDEF" for letter in digits):
            return -1
        code = int(digits, 16)
        for first, last, prefix in self.runs:
            if first <= code <= last and text == f"{prefix}{digits}":
                return code
        return -1

    def found(self, text: str) -> str:
        known = self.aliases.get(text)
        if known is not None:
            return known
        code = syllable_code(text) if text.startswith(SYLLABLE) else self.numbered(text)
        if code >= 0:
            return chr(code)
        if text == "" or "\n" in text or "=" in text:
            return ""
        at = NAMES.find(f"\n{text}\n")
        return "" if at < 0 else chr(self.codes[bisect_right(self.starts, at + 1) - 1])


class Tables:
    def __init__(self) -> None:
        self.properties: Properties | None = None
        self.numbers: dict[int, Number] = {}
        self.forms: Forms | None = None
        self.names: Names | None = None


TABLES: Tables = Tables()


def properties() -> borrow[Properties]:
    global TABLES
    if TABLES.properties is None:
        TABLES.properties = Properties()
    found = TABLES.properties
    if found is None:
        raise RuntimeError("the tables of `unicodedata` are missing")
    return found


def forms() -> borrow[Forms]:
    global TABLES
    if TABLES.forms is None:
        TABLES.forms = Forms()
    found = TABLES.forms
    if found is None:
        raise RuntimeError("the tables of `unicodedata` are missing")
    return found


def names() -> borrow[Names]:
    global TABLES
    if TABLES.names is None:
        TABLES.names = Names()
    found = TABLES.names
    if found is None:
        raise RuntimeError("the tables of `unicodedata` are missing")
    return found


def number_of(character: str, function: str) -> tuple[int, int, float]:
    global TABLES
    code = code_of(character, f"{function}(): argument 1")
    if not TABLES.numbers:
        for word in NUMBERS.split():
            words = word.split(":")
            TABLES.numbers[int(words[0], 16)] = Number(words)
    found = TABLES.numbers.get(code)
    return (-1, -1, -1.0) if found is None else (found.decimal, found.digit, found.numeric)


def is_numeric(character: str) -> bool:
    return ord(character) in TABLES.numbers


def code_of(character: str, place: str) -> int:
    if len(character) != 1:
        raise TypeError(f"{place} must be a unicode character, not a string of length {len(character)}")
    return ord(character)


def category(chr: str, /) -> str:
    return properties().of(code_of(chr, "category(): argument")).category


def bidirectional(chr: str, /) -> str:
    return properties().of(code_of(chr, "bidirectional(): argument")).bidirectional


def east_asian_width(chr: str, /) -> str:
    return properties().of(code_of(chr, "east_asian_width(): argument")).width


def combining(chr: str, /) -> int:
    return properties().of(code_of(chr, "combining(): argument")).combining


def mirrored(chr: str, /) -> int:
    return properties().of(code_of(chr, "mirrored(): argument")).mirrored


def decimal(chr: str, /) -> int:
    found = number_of(chr, "decimal")[0]
    if found < 0:
        raise ValueError("not a decimal")
    return found


def decimal__2[D](chr: str, default: own[D], /) -> int | D:
    found = number_of(chr, "decimal")[0]
    return default if found < 0 else found


def digit(chr: str, /) -> int:
    found = number_of(chr, "digit")[1]
    if found < 0:
        raise ValueError("not a digit")
    return found


def digit__2[D](chr: str, default: own[D], /) -> int | D:
    found = number_of(chr, "digit")[1]
    return default if found < 0 else found


def numeric(chr: str, /) -> float:
    found = number_of(chr, "numeric")[2]
    if not is_numeric(chr):
        raise ValueError("not a numeric character")
    return found


def numeric__2[D](chr: str, default: own[D], /) -> float | D:
    found = number_of(chr, "numeric")[2]
    return found if is_numeric(chr) else default


def name_of(character: str) -> str:
    code = code_of(character, "name(): argument 1")
    syllable = code - FIRST_SYLLABLE
    if 0 <= syllable < SYLLABLES:
        return f"{SYLLABLE}{LEADS[syllable // 588]}{VOWELS[syllable % 588 // 28]}{TAILS[syllable % 28]}"
    return names().name(code)


def name(chr: str, /) -> str:
    found = name_of(chr)
    if not found:
        raise ValueError("no such name")
    return found


def name__2[D](chr: str, default: own[D], /) -> str | D:
    found = name_of(chr)
    return found if found else default


def longest(parts: list[str], text: str) -> int:
    best, length = -1, -1
    for at, part in enumerate(parts):
        if len(part) > length and text.startswith(part):
            best, length = at, len(part)
    return best


def syllable_code(text: str) -> int:
    rest = text[len(SYLLABLE) :]
    lead = longest(LEADS, rest)
    rest = rest[len(LEADS[lead]) :]
    vowel = longest(VOWELS, rest)
    if vowel < 0:
        return -1
    rest = rest[len(VOWELS[vowel]) :]
    return FIRST_SYLLABLE + (lead * 21 + vowel) * 28 + TAILS.index(rest) if rest in TAILS else -1


def lookup(name: str, /) -> str:
    if len(name.encode()) > 256:
        raise KeyError("name too long")
    found = names().found(name.upper()) if name.isascii() else ""
    if not found:
        raise KeyError(f"undefined character name '{name}'")
    return found


def decomposition(chr: str, /) -> str:
    code = code_of(chr, "decomposition(): argument")
    syllable = code - FIRST_SYLLABLE
    if 0 <= syllable < SYLLABLES:
        tail = f" {0x11A7 + syllable % 28:04X}" if syllable % 28 > 0 else ""
        return f"{0x1100 + syllable // 588:04X} {0x1161 + syllable % 588 // 28:04X}{tail}"
    found = forms().spreads.get(code)
    return "" if found is None else found.line


def in_order(codes: inout[list[int]]) -> list[int]:
    table = properties()
    classes = [0 if code < 0x300 else table.of(code).combining for code in codes]
    for at in range(1, len(codes)):
        place = at
        while place > 0 and classes[place - 1] > classes[place] > 0:
            codes[place - 1], codes[place] = codes[place], codes[place - 1]
            classes[place - 1], classes[place] = classes[place], classes[place - 1]
            place -= 1
    return classes


def composed(codes: list[int], classes: list[int]) -> list[int]:
    table = forms()
    made: list[int] = []
    starter = -1
    last = 0
    for at, code in enumerate(codes):
        kind = classes[at]
        if starter >= 0 and (last < kind or last == 0 and starter == len(made) - 1):
            whole = table.joined(made[starter], code)
            if whole >= 0:
                made[starter] = whole
                continue
        if kind == 0:
            starter = len(made)
        last = kind
        made.append(code)
    return made


def normalize(form: str, unistr: str, /) -> str:
    if not unistr:
        return unistr
    if form not in ("NFC", "NFKC", "NFD", "NFKD"):
        raise ValueError("invalid normalization form")
    if unistr.isascii():
        return unistr
    table = forms()
    is_wide = "K" in form
    codes: list[int] = []
    for letter in unistr:
        code = ord(letter)
        if code < 0xA0:
            codes.append(code)
        else:
            table.spread(code, is_wide, codes)
    classes = in_order(codes)
    if form.endswith("C"):
        codes = composed(codes, classes)
    return "".join(chr(code) for code in codes)


def is_normalized(form: str, unistr: str, /) -> bool:
    return normalize(form, unistr) == unistr
