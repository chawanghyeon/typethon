from pathlib import Path

import pytest
from support.native import both

KEYS = """from datetime import datetime, timedelta, timezone
from decimal import Decimal

from typethon import inout


def renamed(d: inout[dict[Decimal, int]], old: Decimal, new: Decimal) -> None:
    n = d.pop(old)
    d[new] = n + 1


def moved(d: inout[dict[datetime, str]], old: datetime) -> None:
    text = d.pop(old)
    d[old.astimezone(timezone(timedelta(hours=9)))] = text + "!"


def swapped(s: inout[set[Decimal]], new: Decimal) -> None:
    s.discard(new)
    s.add(new)


def main() -> None:
    d = {Decimal("2"): 0, Decimal("1.0"): 1}
    renamed(d, Decimal("1.0"), Decimal("1.00"))
    s = {Decimal("1.0")}
    swapped(s, Decimal("1.00"))
    times = {datetime(2024, 1, 2, tzinfo=timezone.utc): "a"}
    moved(times, datetime(2024, 1, 2, tzinfo=timezone.utc))
    print(d, s, [k.isoformat() for k in times], list(times.values()))


if __name__ == "__main__":
    main()
"""
KEYS_CALLER = """from datetime import datetime, timezone
from decimal import Decimal

import mod

d = {Decimal("2"): 0, Decimal("1.0"): 1}
mod.renamed(d, Decimal("1"), Decimal("1.000"))
print(d)
s = {Decimal("1.0")}
mod.swapped(s, Decimal("1.00"))
print(s)
utc = datetime(2024, 1, 2, tzinfo=timezone.utc)
times = {utc: "a"}
mod.moved(times, utc)
print([k.isoformat() for k in times], times[utc])
mod.main()
"""
MOVED = """from typethon import inout


def drop_first(xs: inout[list[float]]) -> float:
    return xs.pop(0)


def put_first(xs: inout[list[str]], x: str) -> None:
    xs.insert(0, x)


def ordered(xs: inout[list[str]]) -> None:
    xs.sort()


def turned(xs: inout[list[tuple[str, int]]]) -> None:
    xs.reverse()


def main() -> None:
    xs = [1.5, 2.0, 3.0]
    names = ["b", "a"]
    pairs = [("x", 1), ("y", 2)]
    print(drop_first(xs), xs)
    put_first(names, "c")
    ordered(names)
    turned(pairs)
    print(names, pairs)


if __name__ == "__main__":
    main()
"""
MOVED_CALLER = """import mod


class Name(str):
    def __repr__(self):
        return f"Name({str(self)})"


xs = [1.5, 2, 3, 4.0]
mod.drop_first(xs)
print(xs)
names = [Name("b"), Name("c"), "a"]
mod.put_first(names, "d")
print(names)
mod.ordered(names)
print(names)
pairs = [(Name("x"), 1), ("y", 2), (Name("z"), 3)]
last = pairs[2]
mod.turned(pairs)
print(pairs, pairs[0] is last)
mod.main()
"""
SUBCLASSES = """from datetime import date, datetime, timedelta

from typethon import inout


def kind(x: date | datetime) -> str:
    if isinstance(x, datetime):
        return "datetime " + x.isoformat()
    return "date " + x.isoformat()


def same(x: tuple[date | datetime, timedelta | int] | None) -> tuple[date | datetime, timedelta | int] | None:
    return x


def add(xs: inout[list[date | datetime]], x: date | datetime) -> list[str]:
    xs.append(x)
    return [kind(y) for y in xs]


def main() -> None:
    xs: list[date | datetime] = [date(2024, 1, 2)]
    print(add(xs, datetime(2024, 1, 2, 3, 4)), same((xs[0], 5)), same(None))


if __name__ == "__main__":
    main()
"""
SUBCLASSES_CALLER = """from datetime import date, datetime, timedelta, timezone

import mod


class Stamp(datetime):
    pass


class Day(date):
    pass


moments = [Stamp(2024, 1, 2, 3, 4, 5), Day(2024, 2, 3), datetime(2024, 3, 4, tzinfo=timezone.utc), date(2024, 4, 5)]
print([mod.kind(x) for x in moments])
for x in moments:
    for y in (timedelta(days=1), 3):
        got = mod.same((x, y))
        print(got[0].isoformat(), isinstance(got[0], datetime), got[0] == x, got[1])
xs = list(moments)
print(mod.add(xs, Stamp(2025, 1, 1, 6)))
print([x.isoformat() for x in xs], [a is b for a, b in zip(xs, moments)])
mod.main()
"""


@pytest.mark.parametrize(
    ("module", "caller"),
    [
        (KEYS, KEYS_CALLER),
        (MOVED, MOVED_CALLER),
        (SUBCLASSES, SUBCLASSES_CALLER),
    ],
    ids=["equal_key", "moved_item", "subclass"],
)
def test_a_changed_argument_keeps_the_objects_cpython_keeps(tmp_path: Path, module: str, caller: str) -> None:
    got, want = both(tmp_path, module, caller)
    assert got == want
