from _digests import Sponge, drawn_below
from os import urandom
from time import time_ns

__all__ = [
    "MAX",
    "NAMESPACE_DNS",
    "NAMESPACE_OID",
    "NAMESPACE_URL",
    "NAMESPACE_X500",
    "NIL",
    "RESERVED_FUTURE",
    "RESERVED_MICROSOFT",
    "RESERVED_NCS",
    "RFC_4122",
    "UUID",
    "getnode",
    "uuid1",
    "uuid3",
    "uuid4",
    "uuid5",
    "uuid6",
    "uuid7",
    "uuid8",
]

RESERVED_NCS = "reserved for NCS compatibility"
RFC_4122 = "specified in RFC 4122"
RESERVED_MICROSOFT = "reserved for Microsoft compatibility"
RESERVED_FUTURE = "reserved for future definition"
LOW_32 = 0xFFFFFFFF
SINCE_1582 = 0x01B21DD213814000
FIELDS = ((32, "a"), (16, "a"), (16, "a"), (8, "an"), (8, "an"), (48, "a"))

Octets = bytes
Fields = tuple[int, int, int, int, int, int]
Words = tuple[int, int, int, int]


def words_of(raw: Octets) -> Words:
    a, b, c, d = [int.from_bytes(raw[at : at + 4], "big") for at in range(0, 16, 4)]
    return a, b, c, d


def words_of_hex(text: str) -> Words:
    plain = text.replace("urn:", "").replace("uuid:", "").strip("{}").replace("-", "")
    if len(plain) != 32:
        raise ValueError("badly formed hexadecimal UUID string")
    wrong = [c for c in plain if c not in "0123456789abcdefABCDEF"]
    if wrong:
        raise ValueError(f"invalid literal for int() with base 16: {plain!r}")
    a, b, c, d = [int(plain[at : at + 8], 16) for at in range(0, 32, 8)]
    return a, b, c, d


def swapped(raw: Octets) -> Octets:
    return raw[3::-1] + raw[5:3:-1] + raw[7:5:-1] + raw[8:]


def words_of_fields(fields: Fields) -> Words:
    low, mid, high, upper, lower, node = fields
    for at, value in enumerate((low, mid, high, upper, lower, node)):
        bits, article = FIELDS[at]
        if not 0 <= value < 1 << bits:
            raise ValueError(f"field {at + 1} out of range (need {article} {bits}-bit value)")
    return low, mid << 16 | high, upper << 24 | lower << 16 | node >> 32, node & LOW_32


def words_of_int(value: int) -> Words:
    if value < 0:
        raise ValueError("int is out of range (need a 128-bit value)")
    return 0, 0, value >> 32, value & LOW_32


def words_for(
    hex: str | None, raw: Octets | None, turned: Octets | None, fields: Fields | None, whole: int | None
) -> Words:
    given = [hex is not None, raw is not None, turned is not None, fields is not None, whole is not None]
    if given.count(True) != 1:
        raise TypeError("one of the hex, bytes, bytes_le, fields, or int arguments must be given")
    if hex is not None:
        return words_of_hex(hex)
    if raw is not None:
        if len(raw) != 16:
            raise ValueError("bytes is not a 16-char string")
        return words_of(raw)
    if turned is not None:
        if len(turned) != 16:
            raise ValueError("bytes_le is not a 16-char string")
        return words_of(swapped(turned))
    if fields is not None:
        return words_of_fields(fields)
    return words_of_int(0 if whole is None else whole)


def marked(words: Words, version: int) -> Words:
    a, b, c, d = words
    return a, b & 0xFFFF0FFF | version << 12, c & 0x3FFFFFFF | 0x80000000, d


@handle
class UUID:
    def __init__(
        self,
        hex: str | None = None,
        bytes: Octets | None = None,
        bytes_le: Octets | None = None,
        fields: Fields | None = None,
        int: int | None = None,
        version: int | None = None,
    ) -> None:
        words = words_for(hex, bytes, bytes_le, fields, int)
        if version is not None:
            if not 1 <= version <= 8:
                raise ValueError("illegal version number")
            words = marked(words, version)
        self._words: Words = words

    def __eq__(self, other: UUID) -> bool:
        return self._words == other._words

    def __lt__(self, other: UUID) -> bool:
        return self._words < other._words

    def __le__(self, other: UUID) -> bool:
        return self._words <= other._words

    def __gt__(self, other: UUID) -> bool:
        return self._words > other._words

    def __ge__(self, other: UUID) -> bool:
        return self._words >= other._words

    def __hash__(self) -> int:
        total = 0
        for word in self._words:
            total = ((total & 0x1FFFFFFF) << 32 | total >> 29) + word
            total = (total & 0x1FFFFFFFFFFFFFFF) + (total >> 61)
        return total % 0x1FFFFFFFFFFFFFFF

    def __int__(self) -> int:
        a, b, c, d = self._words
        if a != 0 or b != 0 or c >= 0x80000000:
            raise OverflowError("a UUID has 128 bits and an int holds 64: read `.bytes` or `.hex`")
        return c << 32 | d

    def __repr__(self) -> str:
        return f"UUID('{self}')"

    def __str__(self) -> str:
        x = self.hex
        return f"{x[:8]}-{x[8:12]}-{x[12:16]}-{x[16:20]}-{x[20:]}"

    @property
    def int(self) -> int:
        return self.__int__()

    @property
    def bytes(self) -> Octets:
        return b"".join([word.to_bytes(4, "big") for word in self._words])

    @property
    def bytes_le(self) -> Octets:
        return swapped(self.bytes)

    @property
    def fields(self) -> Fields:
        return (
            self.time_low,
            self.time_mid,
            self.time_hi_version,
            self.clock_seq_hi_variant,
            self.clock_seq_low,
            self.node,
        )

    @property
    def time_low(self) -> int:
        return self._words[0]

    @property
    def time_mid(self) -> int:
        return self._words[1] >> 16

    @property
    def time_hi_version(self) -> int:
        return self._words[1] & 0xFFFF

    @property
    def clock_seq_hi_variant(self) -> int:
        return self._words[2] >> 24

    @property
    def clock_seq_low(self) -> int:
        return self._words[2] >> 16 & 0xFF

    @property
    def clock_seq(self) -> int:
        return self._words[2] >> 16 & 0x3FFF

    @property
    def node(self) -> int:
        return (self._words[2] & 0xFFFF) << 32 | self._words[3]

    @property
    def time(self) -> int:
        kind = self.version
        if kind == 6:
            return self.time_low << 28 | self.time_mid << 12 | self.time_hi_version & 0xFFF
        if kind == 7:
            return self.time_low << 16 | self.time_mid
        return (self.time_hi_version & 0xFFF) << 48 | self.time_mid << 32 | self.time_low

    @property
    def hex(self) -> str:
        return self.bytes.hex()

    @property
    def urn(self) -> str:
        return f"urn:uuid:{self}"

    @property
    def variant(self) -> str:
        top = self._words[2] >> 29
        if top < 4:
            return RESERVED_NCS
        if top < 6:
            return RFC_4122
        return RESERVED_MICROSOFT if top == 6 else RESERVED_FUTURE

    @property
    def version(self) -> int | None:
        return self.time_hi_version >> 12 if self.variant == RFC_4122 else None

    @inner
    def sent_out(self) -> PackageObject:
        return package_call(python_class(), [package_of_str(self.hex)], "")

    @inner
    @staticmethod
    def is_outside(of: PackageObject) -> bool:
        return package_is_a(of, python_class())

    @inner
    @staticmethod
    def read_in(of: PackageObject, wanted: str) -> UUID:
        if not UUID.is_outside(of):
            not_expected(of, wanted)
        return UUID(str(of))


def python_class() -> PackageObject:
    return package_part("uuid", "uuid", "UUID")


NAMESPACE_DNS: UUID = UUID("6ba7b810-9dad-11d1-80b4-00c04fd430c8")
NAMESPACE_URL: UUID = UUID("6ba7b811-9dad-11d1-80b4-00c04fd430c8")
NAMESPACE_OID: UUID = UUID("6ba7b812-9dad-11d1-80b4-00c04fd430c8")
NAMESPACE_X500: UUID = UUID("6ba7b814-9dad-11d1-80b4-00c04fd430c8")
NIL: UUID = UUID("00000000-0000-0000-0000-000000000000")
MAX: UUID = UUID("ffffffff-ffff-ffff-ffff-ffffffffffff")
NODE: int = int.from_bytes(urandom(6), "big") | 1 << 40
LAST_TIME: int = 0
LAST_MS: int = 0
LAST_COUNT: int = 0


def getnode() -> int:
    return NODE


def ticks() -> int:
    global LAST_TIME
    LAST_TIME = max(time_ns() // 100 + SINCE_1582, LAST_TIME + 1)
    return LAST_TIME


def uuid1(node: int | None = None, clock_seq: int | None = None) -> UUID:
    now = ticks()
    turn = drawn_below(1 << 14) if clock_seq is None else clock_seq
    place = NODE if node is None else node
    fields = (now & LOW_32, now >> 32 & 0xFFFF, now >> 48 & 0xFFF, turn >> 8 & 0x3F, turn & 0xFF, place)
    return UUID(None, None, None, fields, None, 1)


def named(kind: int, version: int, space: UUID, name: str | bytes) -> UUID:
    sponge = Sponge(kind, 64, "")
    sponge.feed(space.bytes)
    sponge.feed(name.encode() if isinstance(name, str) else name)
    return UUID(None, sponge.ended(16), None, None, None, version)


def uuid3(namespace: UUID, name: str | bytes) -> UUID:
    return named(0, 3, namespace, name)


def uuid4() -> UUID:
    return UUID(None, urandom(16), None, None, None, 4)


def uuid5(namespace: UUID, name: str | bytes) -> UUID:
    return named(1, 5, namespace, name)


def uuid6(node: int | None = None, clock_seq: int | None = None) -> UUID:
    now = ticks()
    turn = drawn_below(1 << 14) if clock_seq is None else clock_seq
    place = NODE if node is None else node & 0xFFFFFFFFFFFF
    fields = (now >> 28 & LOW_32, now >> 12 & 0xFFFF, now & 0xFFF, turn >> 8 & 0x3F, turn & 0xFF, place)
    return UUID(None, None, None, fields, None, 6)


def uuid7() -> UUID:
    global LAST_MS, LAST_COUNT
    now = time_ns() // 1000000
    if now > LAST_MS:
        count = drawn_below(1 << 41)
    else:
        now = LAST_MS if now == LAST_MS else LAST_MS + 1
        count = LAST_COUNT + 1
        if count > 0x3FFFFFFFFFF:
            now += 1
            count = drawn_below(1 << 41)
    LAST_MS = now
    LAST_COUNT = count
    raw = (now << 16 | count >> 30 & 0xFFF).to_bytes(8, "big")
    raw += (count & 0x3FFFFFFF).to_bytes(4, "big") + urandom(4)
    return UUID(None, raw, None, None, None, 7)


def uuid8(a: int | None = None, b: int | None = None, c: int | None = None) -> UUID:
    first = drawn_below(1 << 48) if a is None else a & 0xFFFFFFFFFFFF
    second = drawn_below(1 << 12) if b is None else b & 0xFFF
    third = drawn_below(1 << 62) if c is None else c & 0x3FFFFFFFFFFFFFFF
    raw = first.to_bytes(6, "big") + second.to_bytes(2, "big") + third.to_bytes(8, "big")
    return UUID(None, raw, None, None, None, 8)
