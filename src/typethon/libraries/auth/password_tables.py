from functools import cache

from typethon.codegen.headers import header
from typethon.libraries.auth.digest_tables import array, fraction, primes
from typethon.middle.library import Emitted, Support

BCRYPT_PREFIX = "tt_bcrypt_"
ARGON2_PREFIX = "tt_argon2_"
JWT_WHOLE = "tt_jwt_whole("
JWT_SECONDS = "tt_jwt_utc_seconds("
BLOWFISH_WORDS = 18 + 4 * 256
GUARD_BITS = 64
BLAKE_WORDS = 8
JWT_WHOLE_DEFINITION = "static int64_t tt_jwt_whole(int64_t v, int line) { (void)line; return v; }"


def arctan_inverse(x: int, bits: int) -> int:
    power = (1 << bits) // x
    total = power
    square = x * x
    divisor = 1
    sign = -1
    while power:
        power //= square
        divisor += 2
        total += sign * (power // divisor)
        sign = -sign
    return total


def pi_words(count: int) -> list[int]:
    bits = count * 32 + GUARD_BITS
    value = 4 * (4 * arctan_inverse(5, bits) - arctan_inverse(239, bits))
    fractional = value - (3 << bits)
    return [(fractional >> (bits - 32 * (i + 1))) & 0xFFFFFFFF for i in range(count)]


@cache
def blowfish_table() -> str:
    words = ", ".join(f"0x{w:08x}u" for w in pi_words(BLOWFISH_WORDS))
    return f"static const uint32_t tt_bf_pi[{BLOWFISH_WORDS}] = {{{words}}};"


@cache
def blake_table() -> str:
    return array("tt_b2_iv", (fraction(p, 2, 64) for p in primes(BLAKE_WORDS)), 64)


def password_support(emitted: Emitted) -> Support:
    text, found = emitted.text, []
    if BCRYPT_PREFIX in text:
        found += [blowfish_table(), header("crypto/bcrypt.h")]
    if ARGON2_PREFIX in text:
        found += [blake_table(), header("crypto/argon2.h")]
    return Support(found)


def token_support(emitted: Emitted) -> Support:
    whole = [JWT_WHOLE_DEFINITION] if JWT_WHOLE in emitted.text else []
    return Support([*whole, *([header("crypto/jwt_time.h")] if JWT_SECONDS in emitted.text else [])])
