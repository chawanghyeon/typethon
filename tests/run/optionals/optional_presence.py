import re
import uuid
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta, timezone
from decimal import Decimal
from enum import Enum
from pathlib import Path


class C(Enum):
    A = 1


def a(x: date | None, y: datetime | None, z: uuid.UUID | None) -> None:
    print(bool(x), "y" if y else "n", not z)
    if x:
        print(x.year)
    print(x or date.min, y or datetime.min)


def b(f: Callable[[int], int] | None) -> int:
    if f:
        return f(1)
    return 0


def c(t: timedelta | None, d: Decimal | None) -> None:
    if t:
        print("t", t)
    if d:
        print("d", d)


def e(m: C | None, p: Path | None, q: tuple[int, int] | None, z: timezone | None) -> None:
    if m:
        print(m)
    if p:
        print(p)
    if q:
        print(q)
    if z:
        print(z)


def g(s: str) -> None:
    m = re.match("a", s)
    if m:
        print(m.group())


def main() -> None:
    a(date(2020, 1, 1), None, uuid.UUID("0" * 32))
    a(None, datetime(2020, 1, 1), None)
    print(b(None), b(lambda n: n + 1))
    c(timedelta(0), Decimal(0))
    c(timedelta(1), Decimal(1))
    e(C.A, Path(), (0, 0), UTC)
    g("a")


if __name__ == "__main__":
    main()
