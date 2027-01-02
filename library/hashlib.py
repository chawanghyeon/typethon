from collections.abc import Callable
from typing import Self

from typethon import inout

from _digests import HASH, SIZES, Octets, Sponge, known, octets, signed_rounds

__all__ = [
    "algorithms_available",
    "algorithms_guaranteed",
    "blake2b",
    "blake2s",
    "file_digest",
    "md5",
    "new",
    "pbkdf2_hmac",
    "sha1",
    "sha224",
    "sha256",
    "sha384",
    "sha3_224",
    "sha3_256",
    "sha3_384",
    "sha3_512",
    "sha512",
    "shake_128",
    "shake_256",
]
__lacks__ = {"scrypt": "typethon has no `scrypt`: use `hashlib.pbkdf2_hmac`, or `bcrypt` from PyPI in an extension module"}

NAMES = (
    "blake2b",
    "blake2s",
    "md5",
    "sha1",
    "sha224",
    "sha256",
    "sha384",
    "sha3_224",
    "sha3_256",
    "sha3_384",
    "sha3_512",
    "sha512",
    "shake_128",
    "shake_256",
)
algorithms_guaranteed: set[str] = set(NAMES)
algorithms_available: set[str] = set(NAMES)
PIECE = 262144


class HASHXOF:
    def __init__(self, name: str, data: bytes) -> None:
        kind, _, rate, seed = SIZES[name]
        self._name: str = name
        self._block_size: int = rate
        self._sponge: Sponge = Sponge(kind, rate, seed)
        self._sponge.feed(data)

    @property
    def name(self) -> str:
        return self._name

    @property
    def digest_size(self) -> int:
        return 0

    @property
    def block_size(self) -> int:
        return self._block_size

    def update(self: inout[Self], obj: Octets) -> None:
        self._sponge.feed(octets(obj))

    def copy(self) -> HASHXOF:
        made = HASHXOF(self._name, b"")
        made._sponge.taken(self._sponge)
        return made

    def digest(self, length: int) -> bytes:
        if length < 0:
            raise ValueError("length must be non-negative")
        return self._sponge.ended(length)

    def hexdigest(self, length: int) -> str:
        return self.digest(length).hex()


def started(name: str, data: Octets) -> HASH:
    kind, size, rate, seed = SIZES[name]
    sponge = Sponge(kind, rate, seed)
    sponge.feed(octets(data))
    return HASH(name, size, rate, sponge)


def new(name: str, data: Octets = b"", *, usedforsecurity: bool = True) -> HASH:
    if name == "blake2b":
        return blake2b(data)
    if name == "blake2s":
        return blake2s(data)
    plain = known(name)
    if plain == "":
        raise ValueError("unsupported hash type " + name)
    if plain.startswith("shake"):
        raise ValueError(f"`{plain}` gives a digest of any length: call `hashlib.{plain}` and `digest(length)`")
    return started(plain, data)


def md5(data: Octets = b"", *, usedforsecurity: bool = True) -> HASH:
    return started("md5", data)


def sha1(data: Octets = b"", *, usedforsecurity: bool = True) -> HASH:
    return started("sha1", data)


def sha224(data: Octets = b"", *, usedforsecurity: bool = True) -> HASH:
    return started("sha224", data)


def sha256(data: Octets = b"", *, usedforsecurity: bool = True) -> HASH:
    return started("sha256", data)


def sha384(data: Octets = b"", *, usedforsecurity: bool = True) -> HASH:
    return started("sha384", data)


def sha512(data: Octets = b"", *, usedforsecurity: bool = True) -> HASH:
    return started("sha512", data)


def sha3_224(data: Octets = b"", *, usedforsecurity: bool = True) -> HASH:
    return started("sha3_224", data)


def sha3_256(data: Octets = b"", *, usedforsecurity: bool = True) -> HASH:
    return started("sha3_256", data)


def sha3_384(data: Octets = b"", *, usedforsecurity: bool = True) -> HASH:
    return started("sha3_384", data)


def sha3_512(data: Octets = b"", *, usedforsecurity: bool = True) -> HASH:
    return started("sha3_512", data)


def shake_128(data: Octets = b"", *, usedforsecurity: bool = True) -> HASHXOF:
    return HASHXOF("shake_128", octets(data))


def shake_256(data: Octets = b"", *, usedforsecurity: bool = True) -> HASHXOF:
    return HASHXOF("shake_256", octets(data))


def blake(kind: int, size: int, data: Octets, given: tuple[bytes, bytes, bytes]) -> HASH:
    key, salt, person = given
    name, most, part, rate = ("blake2b", 64, 16, 128) if kind == 6 else ("blake2s", 32, 8, 64)
    if not 1 <= size <= most:
        raise ValueError(f"digest_size for {name.capitalize()} must be between 1 and {most} bytes, here it is {size}")
    if len(salt) > part:
        raise ValueError(f"maximum salt length is {part} bytes")
    if len(person) > part:
        raise ValueError(f"maximum person length is {part} bytes")
    if len(key) > most:
        raise ValueError(f"maximum key length is {most} bytes")
    head = bytes_from([size, len(key), 1, 1], "bytes") + b"\0" * (most // 2 - 4)
    seed = head + salt.ljust(part, b"\0") + person.ljust(part, b"\0")
    sponge = Sponge(kind, rate, seed.held)
    if len(key) > 0:
        sponge.feed(key.ljust(rate, b"\0"))
    sponge.feed(octets(data))
    return HASH(name, size, rate, sponge)


def blake2b(
    data: Octets = b"",
    *,
    digest_size: int = 64,
    key: bytes = b"",
    salt: bytes = b"",
    person: bytes = b"",
    usedforsecurity: bool = True,
) -> HASH:
    return blake(6, digest_size, data, (key, salt, person))


def blake2s(
    data: Octets = b"",
    *,
    digest_size: int = 32,
    key: bytes = b"",
    salt: bytes = b"",
    person: bytes = b"",
    usedforsecurity: bool = True,
) -> HASH:
    return blake(7, digest_size, data, (key, salt, person))


def file_digest(fileobj: inout[BinaryIO], digest: str | Callable[[], HASH], /) -> HASH:
    made = new(digest) if isinstance(digest, str) else digest()
    while True:
        piece = fileobj.read(PIECE)
        if len(piece) == 0:
            return made
        made.update(piece)


def pbkdf2_hmac(hash_name: str, password: Octets, salt: Octets, iterations: int, dklen: int | None = None) -> bytes:
    name = known(hash_name)
    if name == "" or name.startswith("shake"):
        raise ValueError("unsupported hash type " + hash_name)
    if iterations < 1:
        raise ValueError("iteration value must be greater than 0.")
    size = SIZES[name][1] if dklen is None else dklen
    if size < 1:
        raise ValueError("key length must be greater than 0.")
    return signed_rounds(name, octets(password), octets(salt), iterations, size)
