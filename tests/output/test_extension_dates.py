from pathlib import Path

from support.native import both, module_output, reported
from support.sanitized_module import sanitized_lines

from typethon import driver

STORE = """from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone, tzinfo
from decimal import Decimal
from uuid import UUID
from zoneinfo import ZoneInfo


@dataclass
class Order:
    id: UUID
    price: Decimal
    at: datetime
    due: date | None = None


class Short(Exception):
    def __init__(self, need: Decimal, on: date) -> None:
        super().__init__(f"{need} on {on}")
        self.need: Decimal = need
        self.on: date = on


def later(at: datetime, by: timedelta) -> datetime:
    return at + by


def moved(at: datetime, zone: tzinfo | None) -> datetime:
    return at.replace(tzinfo=zone)


def zone_of(at: datetime) -> tzinfo | None:
    return at.tzinfo


def same_date(d: date) -> date:
    return d


def same_time(t: time) -> time:
    return t


def same_delta(d: timedelta) -> timedelta:
    return d


def same_fixed(z: timezone) -> timezone:
    return z


def same_zone(z: ZoneInfo) -> ZoneInfo:
    return z


def same_decimal(x: Decimal) -> Decimal:
    return x


def same_id(u: UUID) -> UUID:
    return u


def total(prices: list[Decimal]) -> Decimal:
    return sum(prices, Decimal("0"))


def by_day(orders: list[Order]) -> dict[date, list[Decimal]]:
    found: dict[date, list[Decimal]] = {}
    for order in orders:
        day = order.at.date()
        found.setdefault(day, []).append(order.price)
    return found


def raised(need: Decimal, on: date) -> None:
    raise Short(need, on)


def asked(f: Callable[[datetime], Decimal], at: datetime) -> Decimal:
    return f(at) * 2


def either(value: date | str) -> str:
    return f"{value}"
"""

STORED = """from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from uuid import UUID
from zoneinfo import ZoneInfo

import mod

seoul, paris = ZoneInfo("Asia/Seoul"), ZoneInfo("Europe/Paris")
nine = timezone(timedelta(hours=9))
odd = timezone(timedelta(days=-1, seconds=3, microseconds=5))
stamps = [
    datetime(2024, 1, 2, 3, 4, 5, 6),
    datetime(2024, 10, 27, 2, 30, tzinfo=paris),
    datetime(2024, 10, 27, 2, 30, tzinfo=paris, fold=1),
    datetime(2024, 1, 2, tzinfo=timezone.utc),
    datetime(1, 1, 1, tzinfo=nine),
    datetime(9999, 12, 31, 23, 59, 59, 999999),
    datetime(2024, 1, 2, tzinfo=timezone(timedelta(hours=9), "KST")),
]
for at in stamps:
    same = mod.later(at, timedelta(0))
    print(repr(same), same == at, same.fold, repr(mod.zone_of(at)))
print(repr(mod.later(stamps[1], timedelta(days=1, microseconds=7))))
for zone in (None, nine, odd, timezone.utc, seoul):
    print(repr(mod.moved(stamps[0], zone)))
for d in (date.min, date.max, date(2024, 2, 29)):
    print(repr(mod.same_date(d)))
for t in (time(), time(23, 59, 59, 999999), time(1, 2, tzinfo=nine), time(1, fold=1)):
    print(repr(mod.same_time(t)), mod.same_time(t).fold)
for d in (timedelta.min, timedelta.max, timedelta(microseconds=-1)):
    print(repr(mod.same_delta(d)))
print(repr(mod.same_fixed(odd)), mod.same_fixed(timezone.utc) is timezone.utc, mod.same_zone(seoul) is seoul)
for text in ("0", "-0", "1.50", "1E+5", "-3.14159265358979323846264338327950288419", "NaN", "Infinity"):
    print(repr(mod.same_decimal(Decimal(text))))
u = UUID("12345678-1234-5678-1234-567812345678")
print(repr(mod.same_id(u)), type(mod.same_id(u)) is UUID, mod.total([Decimal("1.10"), Decimal(2)]), mod.total([]))
order = mod.Order(u, Decimal("2.50"), stamps[0])
other = mod.Order(u, Decimal("3"), stamps[3], date(2024, 1, 5))
print(order, other, order == mod.Order(u, Decimal("2.50"), stamps[0]))
order.due = date(2024, 1, 3)
print(order.id, order.price, order.at, order.due)
print(mod.by_day([order, other, order]))
try:
    mod.raised(Decimal("7.0"), date(2024, 1, 3))
except mod.Short as e:
    print(e, repr(e.need), repr(e.on))
print(mod.asked(lambda at: Decimal(at.year), stamps[0]), mod.either(date(2024, 1, 2)), mod.either("x"))
"""

ELSEWHERE = """from datetime import date, datetime, time, timedelta, timezone, tzinfo
from decimal import Decimal
from zoneinfo import ZoneInfo


class Here(tzinfo):
    pass


day = datetime(2024, 1, 2)
"""


def test_the_dates_decimal_and_uuid_of_the_standard_library_cross_as_their_own_classes(tmp_path: Path) -> None:
    got, want = both(tmp_path, STORE, STORED)
    assert got == want


def test_a_zone_typethon_cannot_hold_or_a_value_of_another_class_is_a_type_error(tmp_path: Path) -> None:
    calls = [
        "mod.later(day.replace(tzinfo=Here()), timedelta(1))",
        "mod.moved(day, Here())",
        "mod.same_time(time(1, tzinfo=ZoneInfo('Asia/Seoul')))",
        "mod.same_fixed(timezone(timedelta(0), 'X'))",
        "mod.same_date(day)",
        "mod.later(day.date(), timedelta(1))",
        "mod.total([Decimal(1), 2])",
        "mod.same_id('12345678-1234-5678-1234-567812345678')",
        "mod.asked(lambda at: 1.5, day)",
    ]
    assert module_output(STORE, ELSEWHERE + reported(calls), tmp_path).splitlines() == [
        "TypeError later() argument 'at' must be datetime, not datetime.datetime whose tzinfo is neither a timezone "
        "nor a ZoneInfo of the system's zone files",
        "TypeError moved() argument 'zone' must be tzinfo | None, not Here that is neither a timezone nor a ZoneInfo "
        "of the system's zone files",
        "TypeError same_time() argument 't' must be time, not datetime.time whose tzinfo is not a timezone "
        "without a name",
        "TypeError same_fixed() argument 'z' must be timezone, not datetime.timezone with a name",
        "TypeError same_date() argument 'd' must be date, not datetime.datetime",
        "TypeError later() argument 'at' must be datetime, not datetime.date",
        "TypeError total() argument 'prices' item 1 must be Decimal, not int",
        "TypeError same_id() argument 'u' must be UUID, not str",
        "TypeError result of <lambda>() must be Decimal, not float; write Decimal(...) around it, or change the type "
        "in the Callable",
    ]


def test_the_stub_imports_the_classes_of_the_standard_library_it_names() -> None:
    stub = driver.extension_code(STORE, "mod")[1]
    for line in ("from datetime import datetime", "from decimal import Decimal", "from uuid import UUID"):
        assert f"{line}\n" in stub
    assert "from zoneinfo import ZoneInfo\n" in stub
    assert "def moved(at: datetime, zone: tzinfo | None) -> datetime: ..." in stub
    assert "    due: date | None = ..." in stub


FILES = """from datetime import datetime, tzinfo
from zoneinfo import ZoneInfo


def shown(at: datetime) -> str:
    return at.isoformat()


def same(z: ZoneInfo) -> ZoneInfo:
    return z


def zone(z: tzinfo) -> tzinfo:
    return z
"""

FILE_CALLS = """import zoneinfo
from datetime import datetime
from zoneinfo import ZoneInfo

import mod

with open("/usr/share/zoneinfo/Asia/Tokyo", "rb") as f:
    odd = ZoneInfo.from_file(f, key="America/New_York")
at, york = datetime(2024, 1, 2, 3), ZoneInfo("America/New_York")
"""
SYSTEM = "of the system's zone files"


def test_a_zone_that_is_not_what_its_key_names_is_refused(tmp_path: Path) -> None:
    calls = reported(
        [
            "print(mod.shown(at.replace(tzinfo=york)))",
            "mod.shown(at.replace(tzinfo=odd))",
            "mod.same(odd)",
            "mod.zone(odd)",
            "print(all(mod.same(ZoneInfo.no_cache('Europe/Rome')).key == 'Europe/Rome' for _ in range(100)))",
            "zoneinfo.reset_tzpath(['/nowhere'])",
            "mod.shown(at.replace(tzinfo=york))",
            "zoneinfo.reset_tzpath()",
            "print(mod.shown(at.replace(tzinfo=york)))",
        ]
    )
    assert module_output(FILES, FILE_CALLS + calls, tmp_path).splitlines() == [
        "2024-01-02T03:00:00-05:00",
        "TypeError shown() argument 'at' must be datetime, not datetime.datetime whose tzinfo is neither a timezone "
        f"nor a ZoneInfo {SYSTEM}",
        f"TypeError same() argument 'z' must be ZoneInfo, not zoneinfo.ZoneInfo that is not {SYSTEM}",
        "TypeError zone() argument 'z' must be tzinfo, not zoneinfo.ZoneInfo that is neither a timezone nor a "
        f"ZoneInfo {SYSTEM}",
        "True",
        "TypeError shown() argument 'at' must be datetime, not datetime.datetime whose tzinfo is neither a timezone "
        f"nor a ZoneInfo {SYSTEM}",
        "2024-01-02T03:00:00-05:00",
    ]


CONTEXTS = """from collections.abc import Callable
from decimal import Decimal, getcontext, localcontext


def third(a: Decimal) -> Decimal:
    return a / 3


def within(prec: int, f: Callable[[], None]) -> tuple[Decimal, Decimal]:
    with localcontext() as ctx:
        ctx.prec = prec
        first = Decimal(1) / 3
        f()
        return first, Decimal(1) / 3


def settle(prec: int) -> int:
    getcontext().prec = prec
    return getcontext().prec
"""

CONTEXT_CALLS = """import threading
from decimal import Decimal

import mod

got = []


def alone(work, *given):
    thread = threading.Thread(target=work, args=given)
    thread.start()
    thread.join()


def setting(n):
    mod.settle(n)
    got.append((mod.third(Decimal(1)), mod.within(3, lambda: None)))


print(mod.within(5, lambda: alone(lambda: got.append(mod.third(Decimal(1))))))
print(mod.within(6, lambda: got.append(mod.third(Decimal(2)))))
for n in (4, 7):
    alone(setting, n)
print(got, mod.third(Decimal(1)))
print(mod.settle(9), mod.third(Decimal(1)))
"""


def test_each_thread_has_a_decimal_context_of_its_own(tmp_path: Path) -> None:
    got, want = both(tmp_path, CONTEXTS, CONTEXT_CALLS)
    assert got == want
    assert sanitized_lines(CONTEXTS, CONTEXT_CALLS, tmp_path / "sanitized") == want.splitlines()
