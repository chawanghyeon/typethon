from collections.abc import Sequence

from typethon import borrow

from _digests import drawn_below, encoded, same_text
from os import urandom

__all__ = ["choice", "compare_digest", "randbelow", "randbits", "token_bytes", "token_hex", "token_urlsafe"]
__lacks__ = {"SystemRandom": "typethon has no `SystemRandom`: call `secrets.choice`, `secrets.randbelow` or `secrets.randbits`"}


def token_bytes(nbytes: int | None = None) -> bytes:
    return urandom(32 if nbytes is None else nbytes)


def token_hex(nbytes: int | None = None) -> str:
    return token_bytes(nbytes).hex()


def token_urlsafe(nbytes: int | None = None) -> str:
    return encoded(token_bytes(nbytes), b"-_", False).decode("ascii")


def randbelow(exclusive_upper_bound: int) -> int:
    if exclusive_upper_bound <= 0:
        raise ValueError("Upper bound must be positive.")
    return drawn_below(exclusive_upper_bound)


def randbits(k: int) -> int:
    if k < 0:
        raise ValueError("number of bits must be non-negative")
    if k > 63:
        raise OverflowError("an int holds 63 bits: use `secrets.token_bytes` for more")
    return int.from_bytes(urandom(8), "little", signed=True) & (1 << k) - 1 if k < 63 else drawn_below(9223372036854775807)


def choice[T](seq: Sequence[T]) -> borrow[T]:
    if len(seq) == 0:
        raise IndexError("Cannot choose from an empty sequence")
    return seq[drawn_below(len(seq))]


def compare_digest[T: (str, bytes)](a: T, b: T, /) -> bool:
    return same_text(a, b)
