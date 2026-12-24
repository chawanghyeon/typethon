import math
from collections.abc import Iterable
from functools import cache

from typethon.codegen.headers import header
from typethon.libraries.filesystem.library import GZIP
from typethon.middle.library import Emitted, Support

PREFIX = "tt_digest_"
GZIP_PREFIX = "tt_gzip_"
GZIP_LIVE = "tt_gzip_live("
ROUND_PRIMES = 80
IV_PRIMES = 8
SHA256_ROUNDS = 64
MD5_ROUNDS = 64


def primes(count: int) -> list[int]:
    found: list[int] = []
    n = 2
    while len(found) < count:
        if all(n % p for p in found if p * p <= n):
            found.append(n)
        n += 1
    return found


def iroot(n: int, degree: int) -> int:
    low, high = 0, 1 << (n.bit_length() // degree + 1)
    while low < high:
        mid = (low + high + 1) // 2
        low, high = (mid, high) if mid**degree <= n else (low, mid - 1)
    return low


def fraction(p: int, degree: int, bits: int) -> int:
    return iroot(p << (bits * degree), degree) & ((1 << bits) - 1)


def array(name: str, values: Iterable[int], bits: int) -> str:
    width, suffix = bits // 4, "ULL" if bits == 64 else "U"
    body = ", ".join(f"0x{v:0{width}x}{suffix}" for v in values)
    return f"static const uint{bits}_t {name}[] = {{{body}}};"


@cache
def tables() -> tuple[str, ...]:
    found = primes(ROUND_PRIMES)
    first, second = found[:IV_PRIMES], found[IV_PRIMES : 2 * IV_PRIMES]
    sines = (int(abs(math.sin(i + 1)) * 2**32) for i in range(MD5_ROUNDS))
    return (
        array("tt_sha256_k", (fraction(p, 3, 32) for p in found[:SHA256_ROUNDS]), 32),
        array("tt_sha256_iv", (fraction(p, 2, 32) for p in first), 32),
        array("tt_sha224_iv", (fraction(p, 2, 64) & 0xFFFFFFFF for p in second), 32),
        array("tt_sha512_k", (fraction(p, 3, 64) for p in found), 64),
        array("tt_sha512_iv", (fraction(p, 2, 64) for p in first), 64),
        array("tt_sha384_iv", (fraction(p, 2, 64) for p in second), 64),
        array("tt_md5_t", sines, 32),
    )


def digest_support(emitted: Emitted) -> Support:
    return Support([*tables(), header("crypto/digest.h")] if emitted.served or PREFIX in emitted.text else [])


def gzip_support(emitted: Emitted) -> Support:
    if GZIP_PREFIX not in emitted.text:
        return Support()
    return Support([header(GZIP), *([header("system/gzip_stream.h")] if GZIP_LIVE in emitted.text else [])])
