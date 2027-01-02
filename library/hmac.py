from collections.abc import Callable
from typing import Self

from typethon import inout

from _digests import HASH, SIZES, Octets, Signer, known, octets, same_text

__all__ = ["HMAC", "compare_digest", "digest", "new"]

Hashing = str | Callable[[], HASH]


def named(digestmod: Hashing) -> str:
    given = digestmod if isinstance(digestmod, str) else digestmod().name
    name = known(given)
    if name == "" or name.startswith("shake"):
        raise ValueError("unsupported hash type " + given)
    return name


class HMAC:
    block_size: int
    digest_size: int

    def __init__(self, key: Octets, msg: Octets | None = None, digestmod: Hashing = "") -> None:
        if isinstance(digestmod, str) and digestmod == "":
            raise TypeError("Missing required argument 'digestmod'.")
        self._digest: str = named(digestmod)
        self.digest_size: int = SIZES[self._digest][1]
        self.block_size: int = SIZES[self._digest][2]
        self._signer: Signer = Signer(self._digest, octets(key))
        if msg is not None:
            self._signer.inner.feed(octets(msg))

    @property
    def name(self) -> str:
        return "hmac-" + self._digest

    def update(self: inout[Self], msg: Octets) -> None:
        self._signer.inner.feed(octets(msg))

    def copy(self) -> HMAC:
        made = HMAC(b"", None, self._digest)
        made._signer.taken(self._signer)
        return made

    def digest(self) -> bytes:
        return self._signer.ended()

    def hexdigest(self) -> str:
        return self.digest().hex()


def new(key: Octets, msg: Octets | None = None, digestmod: Hashing = "") -> HMAC:
    return HMAC(key, msg, digestmod)


def digest(key: Octets, msg: Octets, digest: Hashing) -> bytes:
    signer = Signer(named(digest), octets(key))
    signer.inner.feed(octets(msg))
    return signer.ended()


def compare_digest[T: (str, bytes)](a: T, b: T, /) -> bool:
    return same_text(a, b)
