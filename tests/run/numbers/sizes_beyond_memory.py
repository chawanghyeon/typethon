import hashlib
import json
import random
from collections.abc import Callable
from decimal import Decimal, localcontext
from typing import TypeVar

from typethon import own

T = TypeVar("T")
HUGE = 2**62


def tried(name: str, make: Callable[[], T]) -> None:
    try:
        make()
        print(name, "made")
    except (MemoryError, OverflowError, ValueError) as e:
        print(name, type(e).__name__, "" if isinstance(e, MemoryError) else e)


def precise(make: own[Callable[[], Decimal]]) -> Callable[[], Decimal]:
    def made() -> Decimal:
        with localcontext() as c:
            c.prec = 10**18 - 1
            return make()

    return made


def data() -> None:
    tried("bytes", lambda: bytes(HUGE))
    tried("bytearray", lambda: bytearray(HUGE))
    tried("to_bytes", lambda: (1).to_bytes(HUGE, "big"))
    tried("randbytes", lambda: random.randbytes(HUGE))
    tried("pbkdf2", lambda: hashlib.pbkdf2_hmac("sha1", b"a", b"b", 1, HUGE))
    tried("indent", lambda: json.dumps([1], indent=HUGE))


def tabs(size: int) -> None:
    tried("expandtabs", lambda: "a\tb".expandtabs(size))
    tried("bytes expandtabs", lambda: b"a\tb".expandtabs(size))


def text() -> None:
    for size in (HUGE, 2**31, -(2**31) - 1):
        tabs(size)
    tried("times", lambda: "ab" * HUGE)
    tried("bytes times", lambda: b"a" * HUGE)
    tried("zfill", lambda: "a".zfill(HUGE))
    tried("center", lambda: "a".center(HUGE))
    tried("width", lambda: f"{1:{HUGE}}")
    tried("list", lambda: [1] * HUGE)
    print("a\tb".expandtabs(4), b"a\tb".expandtabs(0), "aXbX".replace("X", "yy"), b"ab".replace(b"", b"-"))
    print((5).to_bytes(3, "little"), bytes(3), (0).to_bytes(0, "big"))


def decimals() -> None:
    far = Decimal("1E+999999999999999999")
    tried("fixed", lambda: format(far, "f"))
    tried("fixed places", lambda: format(far, ".2f"))
    tried("percent", lambda: format(far, ".1%"))
    print(format(far, ".2e"), format(far, "g"), format(Decimal("0E+99999999999"), "f"))
    one, two = Decimal(1), Decimal(2)
    tried("divide", precise(lambda: one / 3))
    tried("root", precise(lambda: two.sqrt() + 1))
    tried("power", precise(lambda: two**-3 / 7))
    tried("add", precise(lambda: Decimal("1E+99999999999999999") + 1))
    tried("subtract zero", precise(lambda: Decimal("1E+99999999999999999") - Decimal("0.0")))
    tried("rest", precise(lambda: Decimal("1E+99999999999999999") % 7))
    tried("floor", precise(lambda: Decimal("1E+99999999999999999") // 7))
    tried("quantize", precise(lambda: one.quantize(Decimal("1E-99999999999999999"))))
    print(one / 3, two.sqrt(), Decimal(10) % 7, Decimal("1E+30") + 1, Decimal("1E+5") - Decimal("0.00"))


def main() -> None:
    data()
    text()
    decimals()


if __name__ == "__main__":
    main()
