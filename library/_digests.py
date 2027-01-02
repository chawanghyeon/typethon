from typing import Self

from typethon import inout, own

from os import urandom

__all__ = ["ALPHABET", "HASH", "ascii_octets", "SIZES", "Octets", "Signer", "Sponge", "drawn_below", "encoded", "known", "octets", "same_text", "signed_rounds"]

Octets = bytes | bytearray
WIDE = 400
ALPHABET = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"


def digest_start(into: str, kind: int, rate: int, seed: str) -> bool: ...


def digest_feed(into: str, data: str) -> bool: ...


def digest_end(of: str, size: int) -> str: ...


def digest_rounds(keyed: str, first: str, size: int, rounds: int) -> str: ...


def octets(data: Octets) -> bytes:
    return data if isinstance(data, bytes) else data.seen()


def ascii_octets(data: str | Octets) -> bytes:
    if isinstance(data, str):
        if not data.isascii():
            raise ValueError("string argument should contain only ASCII characters")
        return data.encode("ascii")
    return octets(data)


class Sponge:
    def __init__(self, kind: int, rate: int, seed: str) -> None:
        self.state: str = raw_text_new(WIDE)
        digest_start(self.state, kind, rate, seed)

    def feed(self: inout[Self], data: bytes) -> None:
        digest_feed(self.state, data.held)

    def taken(self: inout[Self], other: Sponge) -> None:
        raw_text_fill(self.state, 0, other.state, 0, WIDE)

    def ended(self, size: int) -> bytes:
        return bytes(digest_end(self.state, size))


SIZES: dict[str, tuple[int, int, int, str]] = {
    "md5": (0, 16, 64, ""),
    "sha1": (1, 20, 64, ""),
    "sha224": (2, 28, 64, "-"),
    "sha256": (2, 32, 64, ""),
    "sha384": (3, 48, 128, "-"),
    "sha512": (3, 64, 128, ""),
    "sha3_224": (4, 28, 144, ""),
    "sha3_256": (4, 32, 136, ""),
    "sha3_384": (4, 48, 104, ""),
    "sha3_512": (4, 64, 72, ""),
    "shake_128": (5, 0, 168, ""),
    "shake_256": (5, 0, 136, ""),
}


def known(name: str) -> str:
    plain = name.lower().replace("-", "_")
    for front in ("sha2_", "sha_"):
        if plain.startswith(front):
            plain = "sha" + plain[len(front) :]
    return plain if plain in SIZES else ""


class Signer:
    def __init__(self, name: str, key: bytes) -> None:
        kind, size, rate, seed = SIZES[name]
        self.size: int = size
        self.rate: int = rate
        self.inner: Sponge = Sponge(kind, rate, seed)
        self.outer: Sponge = Sponge(kind, rate, seed)
        if len(key) > rate:
            whole = Sponge(kind, rate, seed)
            whole.feed(key)
            key = whole.ended(size)
        padded = key + b"\0" * (rate - len(key))
        self.inner.feed(bytes_from([one ^ 0x36 for one in padded], "bytes"))
        self.outer.feed(bytes_from([one ^ 0x5C for one in padded], "bytes"))

    def taken(self: inout[Self], other: Signer) -> None:
        self.inner.taken(other.inner)
        self.outer.taken(other.outer)

    def ended(self) -> bytes:
        last = Sponge(0, 64, "")
        last.taken(self.outer)
        last.feed(self.inner.ended(self.size))
        return last.ended(self.size)


def signed_rounds(name: str, key: bytes, salt: bytes, rounds: int, size: int) -> bytes:
    signer = Signer(name, key)
    keyed = raw_text_new(WIDE * 2)
    raw_text_fill(keyed, 0, signer.inner.state, 0, WIDE)
    raw_text_fill(keyed, WIDE, signer.outer.state, 0, WIDE)
    made = b""
    block = 1
    while len(made) < size:
        first = salt + block.to_bytes(4, "big")
        made += bytes(digest_rounds(keyed, first.held, signer.size, rounds))
        block += 1
    return made[:size]


def encoded(data: bytes, last: bytes = b"+/", is_padded: bool = True) -> bytes:
    letters = ALPHABET[:62] + last
    size = len(data)
    if size == 0:
        return b""
    left = size % 3
    long = size // 3 * 4 + (0 if left == 0 else 4 if is_padded else left + 1)
    text = raw_text_new(long)
    spot = 0
    for at in range(0, size - left, 3):
        three = data[at] << 16 | data[at + 1] << 8 | data[at + 2]
        raw_text_put(text, spot, letters[three >> 18])
        raw_text_put(text, spot + 1, letters[three >> 12 & 63])
        raw_text_put(text, spot + 2, letters[three >> 6 & 63])
        raw_text_put(text, spot + 3, letters[three & 63])
        spot += 4
    if left > 0:
        three = data[size - left] << 16 | (data[size - 1] << 8 if left == 2 else 0)
        for place in range(4 if is_padded else left + 1):
            raw_text_put(text, spot + place, letters[three >> (18 - 6 * place) & 63] if place <= left else 61)
    return bytes(raw_text_end(text, long, long))


def same_text[T: (str, bytes)](a: T, b: T) -> bool:
    if isinstance(a, str):
        if not (a.isascii() and b.isascii()):
            raise TypeError("comparing strings with non-ASCII characters is not supported")
        return same_bytes(a.encode("ascii"), b.encode("ascii"))
    else:
        return same_bytes(a, b)


def same_bytes(a: bytes, b: bytes) -> bool:
    differs = len(a) ^ len(b)
    for at in range(len(a)):
        differs |= a[at] ^ (b[at] if at < len(b) else 0)
    return differs == 0


def drawn_below(limit: int) -> int:
    bits = (limit - 1).bit_length()
    count = (bits + 7) // 8
    while True:
        found = int.from_bytes(urandom(count), "big") >> (count * 8 - bits) if bits > 0 else 0
        if found < limit:
            return found


class HASH:
    def __init__(self, name: str, digest_size: int, block_size: int, sponge: own[Sponge]) -> None:
        self._name: str = name
        self._digest_size: int = digest_size
        self._block_size: int = block_size
        self._sponge: Sponge = sponge

    @property
    def name(self) -> str:
        return self._name

    @property
    def digest_size(self) -> int:
        return self._digest_size

    @property
    def block_size(self) -> int:
        return self._block_size

    def update(self: inout[Self], obj: Octets) -> None:
        self._sponge.feed(octets(obj))

    def copy(self) -> HASH:
        sponge = Sponge(0, 64, "")
        sponge.taken(self._sponge)
        return HASH(self._name, self._digest_size, self._block_size, sponge)

    def digest(self) -> bytes:
        return self._sponge.ended(self._digest_size)

    def hexdigest(self) -> str:
        return self.digest().hex()
