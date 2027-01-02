from typethon import inout

from _digests import Octets, ascii_octets, encoded, octets
from binascii import Error, a2b_base64, b2a_base64, unhexlify

__all__ = [
    "a85decode",
    "a85encode",
    "b16decode",
    "b16encode",
    "b32decode",
    "b32encode",
    "b32hexdecode",
    "b32hexencode",
    "b64decode",
    "b64encode",
    "b85decode",
    "b85encode",
    "decode",
    "decodebytes",
    "encode",
    "encodebytes",
    "standard_b64decode",
    "standard_b64encode",
    "urlsafe_b64decode",
    "urlsafe_b64encode",
    "z85decode",
    "z85encode",
]

LETTERS_32 = b"ABCDEFGHIJKLMNOPQRSTUVWXYZ234567"
LETTERS_HEX = b"0123456789ABCDEFGHIJKLMNOPQRSTUV"
LETTERS_85 = b"0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz!#$%&()*+-;<=>?@^_`{|}~"
LETTERS_Z85 = b"0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ.-:+=^!/*?&<>()[]{}@%$#"
LETTERS_A85 = bytes_from([33 + at for at in range(85)], "bytes")
LINE = 57


def b64encode(s: Octets, altchars: Octets | None = None) -> bytes:
    if altchars is None:
        return encoded(octets(s))
    last = octets(altchars)
    assert len(last) == 2, repr(altchars)
    return encoded(octets(s), last)


def b64decode(s: str | Octets, altchars: str | Octets | None = None, validate: bool = False) -> bytes:
    raw = ascii_octets(s)
    if altchars is not None:
        last = ascii_octets(altchars)
        assert len(last) == 2, repr(altchars)
        raw = raw.translate(bytes.maketrans(last, b"+/"))
    return a2b_base64(raw, strict_mode=validate)


def standard_b64encode(s: Octets) -> bytes:
    return encoded(octets(s))


def standard_b64decode(s: str | Octets) -> bytes:
    return a2b_base64(s)


def urlsafe_b64encode(s: Octets) -> bytes:
    return encoded(octets(s), b"-_")


def urlsafe_b64decode(s: str | Octets) -> bytes:
    return b64decode(s, b"-_")


def encodebytes(s: Octets) -> bytes:
    raw = octets(s)
    return b"".join([b2a_base64(raw[at : at + LINE]) for at in range(0, len(raw), LINE)])


def decodebytes(s: Octets) -> bytes:
    return a2b_base64(s)


def encode(input: inout[BinaryIO], output: inout[BinaryIO]) -> None:
    output.write(encodebytes(input.read()))


def decode(input: inout[BinaryIO], output: inout[BinaryIO]) -> None:
    while line := input.readline():
        output.write(a2b_base64(line))


def b16encode(s: Octets) -> bytes:
    return octets(s).hex().upper().encode("ascii")


def b16decode(s: str | Octets, casefold: bool = False) -> bytes:
    raw = ascii_octets(s)
    for byte in raw:
        if not (48 <= byte <= 57 or 65 <= byte <= 70 or casefold and 97 <= byte <= 102):
            raise Error("Non-base16 digit found")
    return unhexlify(raw)


def spread_32(raw: bytes, letters: bytes) -> bytes:
    maker = TextMaker()
    for at in range(0, len(raw), 5):
        part = raw[at : at + 5]
        held = int.from_bytes(part.ljust(5, b"\0"), "big")
        used = (len(part) * 8 + 4) // 5
        for place in range(8):
            maker.add_byte(letters[held >> (35 - 5 * place) & 31] if place < used else 61)
    return bytes(maker.done())


def joined_32(s: str | Octets, letters: bytes, casefold: bool, one: str | bytes | None) -> bytes:
    raw = ascii_octets(s)
    size = len(raw)
    if size % 8 != 0:
        raise Error("Incorrect padding")
    if one is not None:
        letter = ascii_octets(one)
        assert len(letter) == 1, repr(one)
        raw = raw.translate(bytes.maketrans(b"01", b"O" + letter))
    if casefold:
        raw = raw.upper()
    raw = raw.rstrip(b"=")
    spare = size - len(raw)
    made = bytearray()
    for at in range(0, len(raw), 8):
        held = 0
        part = raw[at : at + 8]
        for byte in part:
            value = letters.find(byte)
            if value < 0:
                raise Error("Non-base32 digit found")
            held = held << 5 | value
        held <<= 5 * (8 - len(part))
        made += held.to_bytes(5, "big")[: len(part) * 5 // 8]
    if spare not in (0, 1, 3, 4, 6):
        raise Error("Incorrect padding")
    return made.seen()


def b32encode(s: Octets) -> bytes:
    return spread_32(octets(s), LETTERS_32)


def b32decode(s: str | Octets, casefold: bool = False, map01: str | bytes | None = None) -> bytes:
    return joined_32(s, LETTERS_32, casefold, map01)


def b32hexencode(s: Octets) -> bytes:
    return spread_32(octets(s), LETTERS_HEX)


def b32hexdecode(s: str | Octets, casefold: bool = False) -> bytes:
    return joined_32(s, LETTERS_HEX, casefold, None)


def five_of(held: int, letters: bytes) -> bytes:
    found = [0, 0, 0, 0, 0]
    for place in range(4, -1, -1):
        found[place] = letters[held % 85]
        held //= 85
    return bytes_from(found, "bytes")


def spread_85(raw: bytes, letters: bytes, pad: bool, short: tuple[bool, bool]) -> bytes:
    made = bytearray()
    for at in range(0, len(raw), 4):
        part = raw[at : at + 4]
        held = int.from_bytes(part.ljust(4, b"\0"), "big")
        is_whole = pad or len(part) == 4
        if short[0] and held == 0 and is_whole:
            made += b"z"
        elif short[1] and held == 0x20202020:
            made += b"y"
        else:
            made += five_of(held, letters)[: 5 if is_whole else len(part) + 1]
    return made.seen()


def joined_85(raw: bytes, letters: bytes, name: str) -> bytes:
    made = bytearray()
    spare = -len(raw) % 5
    whole = raw + letters[84:] * spare
    for at in range(0, len(whole), 5):
        held = 0
        for place in range(5):
            value = letters.find(whole[at + place : at + place + 1])
            if value < 0:
                raise ValueError(f"bad {name} character at position {at + place}")
            held = held * 85 + value
        if held > 0xFFFFFFFF:
            raise ValueError(f"{name} overflow in hunk starting at byte {at}")
        made += held.to_bytes(4, "big")
    return made.seen()[: len(made) - spare]


def b85encode(b: Octets, pad: bool = False) -> bytes:
    return spread_85(octets(b), LETTERS_85, pad, (False, False))


def b85decode(b: str | Octets) -> bytes:
    return joined_85(ascii_octets(b), LETTERS_85, "base85")


def z85encode(s: Octets) -> bytes:
    return spread_85(octets(s), LETTERS_Z85, False, (False, False))


def z85decode(s: str | Octets) -> bytes:
    return joined_85(ascii_octets(s), LETTERS_Z85, "z85")


def a85encode(
    b: Octets, *, foldspaces: bool = False, wrapcol: int = 0, pad: bool = False, adobe: bool = False
) -> bytes:
    made = spread_85(octets(b), LETTERS_A85, pad, (True, foldspaces))
    if adobe:
        made = b"<~" + made
    if wrapcol != 0:
        wide = max(2 if adobe else 1, wrapcol)
        lines = [made[at : at + wide] for at in range(0, len(made), wide)]
        if adobe and len(lines[-1]) + 2 > wide:
            lines.append(b"")
        made = b"\n".join(lines)
    return made + b"~>" if adobe else made


def a85decode(
    b: str | Octets, *, foldspaces: bool = False, adobe: bool = False, ignorechars: bytes = b" \t\n\r\v"
) -> bytes:
    raw = ascii_octets(b)
    if adobe:
        if not raw.endswith(b"~>"):
            raise ValueError("Ascii85 encoded byte sequences must end with b'~>'")
        raw = raw[2:-2] if raw.startswith(b"<~") else raw[:-2]
    made = bytearray()
    held = count = 0
    for byte in raw + b"uuuu":
        if 33 <= byte <= 117:
            held = held * 85 + byte - 33
            count += 1
            if count == 5:
                if held > 0xFFFFFFFF:
                    raise ValueError("Ascii85 overflow")
                made += held.to_bytes(4, "big")
                held = count = 0
        elif byte == 122 or foldspaces and byte == 121:
            if count > 0:
                raise ValueError(f"{chr(byte)} inside Ascii85 5-tuple")
            made += b"\0\0\0\0" if byte == 122 else b"    "
        elif byte not in ignorechars:
            raise ValueError(f"Non-Ascii85 digit found: {chr(byte)}")
    return made.seen()[: len(made) - (4 - count)] if count < 4 else made.seen()
