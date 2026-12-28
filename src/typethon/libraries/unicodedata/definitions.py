from __future__ import annotations

from typing import Final

unidata_version: Final = ""
ONLY_ARGUMENT: Final = ""
FIRST_ARGUMENT: Final = ""
EXACT_NUMBERED: Final = 1
EXACT_SYLLABLES: Final = 1
LEADS: Final = ""
VOWELS: Final = ""
TAILS: Final = ""
FIRST_SYLLABLE: Final = 0xAC00
SYLLABLE: Final = "HANGUL SYLLABLE "
UNIFIED: Final = "CJK UNIFIED IDEOGRAPH-"
HEX_DIGITS: Final = "0123456789ABCDEF"
LONGEST_NAME: Final = 256
FORMS: Final = ("NFC", "NFKC", "NFD", "NFKD")


def code_of(character: str, function: str, refusal: str) -> int:
    if len(character) != 1:
        raise TypeError(refusal.replace("@", function).replace("#", str(len(character))))
    return ord(character)


def category(character: str, /) -> str:
    return ttw__native_ucd_category(code_of(character, "category", ONLY_ARGUMENT))


def bidirectional(character: str, /) -> str:
    return ttw__native_ucd_bidirectional(code_of(character, "bidirectional", ONLY_ARGUMENT))


def east_asian_width(character: str, /) -> str:
    return ttw__native_ucd_width(code_of(character, "east_asian_width", ONLY_ARGUMENT))


def combining(character: str, /) -> int:
    return ttw__native_ucd_combining(code_of(character, "combining", ONLY_ARGUMENT))


def mirrored(character: str, /) -> int:
    return ttw__native_ucd_mirrored(code_of(character, "mirrored", ONLY_ARGUMENT))


def decimal_or_none(character: str, /) -> int | None:
    found = ttw__native_ucd_decimal(code_of(character, "decimal", FIRST_ARGUMENT))
    return found if found >= 0 else None


def decimal_or(character: str, default: int, /) -> int:
    found = ttw__native_ucd_decimal(code_of(character, "decimal", FIRST_ARGUMENT))
    return found if found >= 0 else default


def decimal(character: str, /) -> int:
    found = ttw__native_ucd_decimal(code_of(character, "decimal", FIRST_ARGUMENT))
    if found < 0:
        raise ValueError("not a decimal")
    return found


def digit_or_none(character: str, /) -> int | None:
    found = ttw__native_ucd_digit(code_of(character, "digit", FIRST_ARGUMENT))
    return found if found >= 0 else None


def digit_or(character: str, default: int, /) -> int:
    found = ttw__native_ucd_digit(code_of(character, "digit", FIRST_ARGUMENT))
    return found if found >= 0 else default


def digit(character: str, /) -> int:
    found = ttw__native_ucd_digit(code_of(character, "digit", FIRST_ARGUMENT))
    if found < 0:
        raise ValueError("not a digit")
    return found


def numeric_or_none(character: str, /) -> float | None:
    found = ttw__native_ucd_numeric(code_of(character, "numeric", FIRST_ARGUMENT))
    return found if found == found else None


def numeric_or(character: str, default: float, /) -> float:
    found = ttw__native_ucd_numeric(code_of(character, "numeric", FIRST_ARGUMENT))
    return found if found == found else default


def numeric(character: str, /) -> float:
    found = ttw__native_ucd_numeric(code_of(character, "numeric", FIRST_ARGUMENT))
    if found != found:
        raise ValueError("not a numeric character")
    return found


def name_of(code: int) -> str:
    syllable = code - FIRST_SYLLABLE
    if syllable < 0 or syllable >= 11172:
        return ttw__native_ucd_name(code)
    lead = LEADS.split(" ")[syllable // 588]
    vowel = VOWELS.split(" ")[syllable % 588 // 28]
    return f"{SYLLABLE}{lead}{vowel}{TAILS.split(' ')[syllable % 28]}"


def name_or_none(character: str, /) -> str | None:
    found = name_of(code_of(character, "name", FIRST_ARGUMENT))
    return found if found != "" else None


def name_or(character: str, default: str, /) -> str:
    found = name_of(code_of(character, "name", FIRST_ARGUMENT))
    return found if found != "" else default


def name(character: str, /) -> str:
    found = name_of(code_of(character, "name", FIRST_ARGUMENT))
    if found == "":
        raise ValueError("no such name")
    return found


def longest(parts: list[str], text: str) -> int:
    best, length = -1, -1
    for i in range(len(parts)):
        if len(parts[i]) > length and text.startswith(parts[i]):
            best, length = i, len(parts[i])
    return best


def syllable_code(text: str) -> int:
    leads, vowels, tails = LEADS.split(" "), VOWELS.split(" "), TAILS.split(" ")
    lead = longest(leads, text)
    rest = text[len(leads[lead]) :]
    vowel = longest(vowels, rest)
    if vowel == -1:
        return -1
    ending = rest[len(vowels[vowel]) :]
    tail = longest(tails, ending)
    return FIRST_SYLLABLE + (lead * 21 + vowel) * 28 + tail if ending == tails[tail] else -1


def numbered_code(text: str, upper: str) -> int:
    digits = upper.rpartition("-")[2]
    if len(digits) < 4 or len(digits) > 5 or not all(c in HEX_DIGITS for c in digits):
        return -1
    unified = upper == f"{UNIFIED}{digits}"
    if unified and EXACT_NUMBERED == 1 and text != upper:
        return -1
    code = int(digits, 16)
    named = ttw__native_ucd_name(code)
    return code if named == upper or (unified and named.startswith(UNIFIED)) else -1


def code_named(text: str) -> int:
    if not text.isascii():
        return -1
    upper = text.upper()
    if upper.startswith(SYLLABLE):
        return syllable_code(upper[len(SYLLABLE) :]) if EXACT_SYLLABLES == 0 or text == upper else -1
    code = numbered_code(text, upper)
    return ttw__native_ucd_lookup(upper) if code == -1 else code


def lookup(text: str, /) -> str:
    if len(text.encode()) > LONGEST_NAME:
        raise KeyError("name too long")
    code = code_named(text)
    if code == -1:
        raise KeyError(f"undefined character name '{text}'")
    return chr(code)


def normalize(form: str, text: str, /) -> str:
    if text == "":
        return text
    if form not in FORMS:
        raise ValueError("invalid normalization form")
    return ttw__native_ucd_normalize(text, "K" in form, form.endswith("C"))


def is_normalized(form: str, text: str, /) -> bool:
    if text == "":
        return True
    if form not in FORMS:
        raise ValueError("invalid normalization form")
    return ttw__native_ucd_normalize(text, "K" in form, form.endswith("C")) == text


__all__ = [
    "bidirectional",
    "category",
    "combining",
    "decimal",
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
