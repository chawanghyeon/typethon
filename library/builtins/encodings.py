from typing import Self

from typethon import inout

__all__ = []

UTF_8 = 0
ASCII = 1
LATIN_1 = 2
CP1252 = 3
UTF_8_SIG = 4
UTF_16_LE = 5
UTF_16_BE = 6
UTF_16 = 7
UTF_32_LE = 8
UTF_32_BE = 9
UTF_32 = 10
CODEC_NAMES = "utf-8 ascii iso8859-1 cp1252 utf-8-sig utf-16-le utf-16-be utf-16 utf-32-le utf-32-be utf-32"
SPELLINGS = (
    " utf_8 utf8 u8 utf cp65001 utf8_ucs2 utf8_ucs4 |"
    " ascii us_ascii us 646 cp367 csascii ibm367 iso646_us iso_646.irv_1991 iso_ir_6 ansi_x3.4_1968 ansi_x3.4_1986 ansi_x3_4_1968 |"
    " latin_1 latin1 latin l1 iso8859_1 iso_8859_1 iso8859 8859 cp819 csisolatin1 ibm819 iso_8859_1_1987 iso_ir_100 |"
    " cp1252 1252 windows_1252 |"
    " utf_8_sig |"
    " utf_16_le utf_16le unicodelittleunmarked |"
    " utf_16_be utf_16be unicodebigunmarked |"
    " utf_16 utf16 u16 |"
    " utf_32_le utf_32le |"
    " utf_32_be utf_32be |"
    " utf_32 utf32 u32 "
)
CP1252_HIGH = "€\x81‚ƒ„…†‡ˆ‰Š‹Œ\x8dŽ\x8f\x90‘’“”•–—˜™š›œ\x9džŸ"


def spelled(encoding: str) -> str:
    maker = TextMaker()
    is_apart = False
    for letter in encoding:
        if letter == "." or letter.isascii() and letter.isalnum():
            if is_apart and maker.size > 0:
                maker.add("_")
            maker.add(letter.lower())
            is_apart = False
        else:
            is_apart = True
    return maker.done()


def codec_of(name: str) -> int:
    if name == "utf-8" or name == "UTF-8":
        return UTF_8
    if name == "ascii":
        return ASCII
    if name == "latin-1":
        return LATIN_1
    if "\0" in name:
        raise ValueError("embedded null character")
    known = spelled(name)
    bare = known.replace(".", "_")
    for codec, spellings in enumerate(SPELLINGS.split("|")):
        if f" {known} " in spellings or bare != known and spellings.find(f" {bare} ") > 0:
            return codec
    raise LookupError(f"unknown encoding: {name}")


def codec_shown(codec: int) -> str:
    return CODEC_NAMES.split()[codec]


def codec_name(codec: int) -> str:
    return "latin-1" if codec == LATIN_1 else "charmap" if codec == CP1252 else codec_shown(codec)


def is_wide(codec: int) -> bool:
    return codec >= UTF_16_LE


def unit_size(codec: int) -> int:
    return 1 if codec < UTF_16_LE else 2 if codec <= UTF_16 else 4


def mark_size(codec: int) -> int:
    return 3 if codec == UTF_8_SIG else 2 if codec == UTF_16 else 4 if codec == UTF_32 else 0


def mark_of(codec: int) -> bytes:
    return b"\xef\xbb\xbf" if codec == UTF_8_SIG else b"\xff\xfe" if codec == UTF_16 else b"\xff\xfe\0\0"


def without_mark(codec: int) -> int:
    return UTF_8 if codec == UTF_8_SIG else UTF_16_LE if codec == UTF_16 else UTF_32_LE


def marked_as(codec: int, data: bytes) -> tuple[int, int]:
    size = mark_size(codec)
    if data.startswith(mark_of(codec)):
        return without_mark(codec), size
    if codec == UTF_16 and data.startswith(b"\xfe\xff"):
        return UTF_16_BE, size
    if codec == UTF_32 and data.startswith(b"\0\0\xfe\xff"):
        return UTF_32_BE, size
    return without_mark(codec), 0


def unit_at(data: bytes, at: int, codec: int) -> int:
    held = data.held
    if codec < UTF_16_LE:
        return raw_text_byte(held, at)
    first, second = raw_text_byte(held, at), raw_text_byte(held, at + 1)
    if codec == UTF_16_LE:
        return first | second << 8
    if codec == UTF_16_BE:
        return first << 8 | second
    third, fourth = raw_text_byte(held, at + 2), raw_text_byte(held, at + 3)
    if codec == UTF_32_LE:
        return first | second << 8 | third << 16 | fourth << 24
    return first << 24 | second << 16 | third << 8 | fourth


def whole_part(data: bytes, codec: int, joins: bool) -> int:
    size = len(data)
    unit = unit_size(codec)
    end = tail_start(data) if codec == UTF_8 else size - size % unit
    if end < unit:
        return end
    last = unit_at(data, end - unit, codec)
    is_open = unit == 2 and 0xD800 <= last < 0xDC00 or joins and last == 13 and (codec != UTF_8 or end == size)
    return end - unit if is_open else end


def letter_room(data: bytes, at: int, codec: int) -> int:
    unit = unit_size(codec)
    left = len(data) - at
    if left < unit:
        return left
    first = unit_at(data, at, codec)
    if codec == UTF_8 and first >= 128:
        return letter_size(data, at)
    return min(2 * unit, left) if unit == 2 and 0xD800 <= first < 0xDC00 else unit


def wrong_wide(data: bytes, at: int, codec: int) -> tuple[int, str]:
    unit = unit_size(codec)
    left = len(data) - at
    if left < unit:
        return left, "truncated data"
    first = unit_at(data, at, codec)
    if unit == 4:
        if first > 0x10FFFF:
            return 4, "code point not in range(0x110000)"
        return (4, "code point in surrogate code point range") if 0xD800 <= first <= 0xDFFF else (0, "")
    if first < 0xD800 or first > 0xDFFF:
        return 0, ""
    if first >= 0xDC00:
        return 2, "illegal encoding"
    if left < 4:
        return left, "unexpected end of data"
    second = unit_at(data, at + 2, codec)
    return (0, "") if 0xDC00 <= second <= 0xDFFF else (2, "illegal UTF-16 surrogate")


def wide_text(data: bytes, codec: int, start: int, errors: str) -> str:
    maker = TextMaker()
    at = start
    size = len(data)
    unit = unit_size(codec)
    while at < size:
        if at + unit <= size:
            first = unit_at(data, at, codec)
            if first < 128:
                maker.add_byte(first)
                at += unit
                continue
        wrong, reason = wrong_wide(data, at, codec)
        if wrong > 0:
            if errors == "strict":
                raise UnicodeDecodeError(codec_name(codec), data, at, at + wrong, reason)
            maker.add(undecoded(data.cut(at, wrong), errors))
            at += wrong
            continue
        code = unit_at(data, at, codec)
        if unit == 2 and code >= 0xD800 and code <= 0xDFFF:
            code = 0x10000 + ((code - 0xD800) << 10) + unit_at(data, at + 2, codec) - 0xDC00
            at += 2
        at += unit
        maker.add(chr_int(code))
    return maker.done()


def wide_bytes(text: str, codec: int) -> bytes:
    maker = TextMaker()
    unit = unit_size(codec)
    is_little = codec == UTF_16_LE or codec == UTF_32_LE
    maker.reserve(unit * raw_text_letters(text))
    for letter in text:
        code = ord(letter)
        if unit == 2 and code > 0xFFFF:
            over = code - 0x10000
            add_unit(maker, 0xD800 + (over >> 10), unit, is_little)
            code = 0xDC00 + (over & 1023)
        add_unit(maker, code, unit, is_little)
    return bytes(maker.done())


def add_unit(maker: inout[TextMaker], code: int, unit: int, is_little: bool) -> None:
    for at in range(unit):
        place = at if is_little else unit - 1 - at
        maker.add_byte(code >> (8 * place) & 255)


def page_letter(byte: int, codec: int) -> str:
    if codec < LATIN_1:
        return ""
    if codec == CP1252 and byte < 160:
        letter = CP1252_HIGH[byte - 128]
        return "" if ord(letter) == byte else letter
    return number_letter(byte)


def page_byte(letter: str, codec: int) -> int:
    code = ord(letter)
    if code < 128 or code < 256 and (codec == LATIN_1 or codec == CP1252 and code >= 160):
        return code
    place = CP1252_HIGH.find(letter) if codec == CP1252 and code >= 256 else -1
    return 128 + place if place >= 0 else -1


def unencodable(codec: int) -> str:
    if codec == CP1252:
        return "character maps to <undefined>"
    return f"ordinal not in range({128 if codec == ASCII else 256})"


def str_encode(text: str, encoding: str = "utf-8", errors: str = "strict") -> bytes:
    codec = codec_of(encoding)
    size = mark_size(codec)
    if size > 0:
        return mark_of(codec) + encoded_as(text, without_mark(codec), errors)
    return encoded_as(text, codec, errors)


def encoded_as(text: str, codec: int, errors: str) -> bytes:
    if codec == UTF_8:
        return bytes(text)
    if codec >= UTF_16_LE:
        return wide_bytes(text, codec)
    if str_isascii(text):
        return bytes(text)
    maker = TextMaker()
    known = [page_byte(letter, codec) for letter in text]
    at = 0
    while at < len(known):
        if known[at] >= 0:
            maker.add_byte(known[at])
            at += 1
            continue
        end = at + 1
        while end < len(known) and known[end] < 0:
            end += 1
        if errors in ("strict", "surrogateescape", "surrogatepass"):
            raise UnicodeEncodeError(codec_name(codec), text, at, end, unencodable(codec))
        maker.add(unencoded(text[at:end], errors))
        at = end
    return bytes(maker.done())


class Marked:
    def __init__(self, codec: int, is_at_start: bool) -> None:
        self.codec: int = codec
        self.now: int = without_mark(codec) if mark_size(codec) > 0 else codec
        self.to_read: bool = is_at_start and mark_size(codec) > 0
        self.to_write: bool = self.to_read

    def restart(self: inout[Self]) -> None:
        self.to_read = mark_size(self.codec) > 0
        self.to_write = self.to_read

    def go_on(self: inout[Self]) -> None:
        self.to_read = False
        self.to_write = False

    def skips(self: inout[Self], data: bytes, is_last: bool) -> int:
        if not self.to_read:
            return 0
        size = mark_size(self.codec)
        if len(data) < size and not is_last:
            return -1
        self.to_read = False
        self.now, size = marked_as(self.codec, data)
        return size

    def encoded(self: inout[Self], text: str, errors: str) -> bytes:
        made = encoded_as(text, self.now, errors)
        if not self.to_write:
            return made
        self.to_write = False
        return mark_of(self.codec) + made
