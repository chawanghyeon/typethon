from collections.abc import Iterator
from typing import Self

from _clock import broken, clock_ticks, formatted, read_zone, seconds_of, zone_names
from _strptime import DAYS, MONTHS, scanned

__all__ = [
    "altzone",
    "asctime",
    "ctime",
    "daylight",
    "gmtime",
    "localtime",
    "mktime",
    "monotonic",
    "monotonic_ns",
    "perf_counter",
    "perf_counter_ns",
    "process_time",
    "process_time_ns",
    "sleep",
    "strftime",
    "strptime",
    "struct_time",
    "thread_time",
    "thread_time_ns",
    "time",
    "time_ns",
    "timezone",
    "tzname",
    "tzset",
]
__lacks__ = {
    "clock_gettime": "write `time.time()`, `time.monotonic()` or `time.process_time()`, one for each clock",
    "get_clock_info": "every clock here counts in nanoseconds",
}

NAMES = ("year", "mon", "mday", "hour", "min", "sec", "wday", "yday", "isdst")
SECOND = 1000000000


def pause(seconds: float) -> None: ...


class struct_time:  # noqa: N801
    def __init__(self, sequence: tuple[int, ...]) -> None:
        count = len(sequence)
        if count < 9:
            raise TypeError(f"time.struct_time() takes an at least 9-sequence ({count}-sequence given)")
        if count > 9:
            raise TypeError(f"time.struct_time() takes an at most 9-sequence ({count}-sequence given)")
        self.fields: tuple[int, ...] = sequence
        self.zone: str | None = None
        self.offset: int | None = None

    @property
    def tm_year(self) -> int:
        return self.fields[0]

    @property
    def tm_mon(self) -> int:
        return self.fields[1]

    @property
    def tm_mday(self) -> int:
        return self.fields[2]

    @property
    def tm_hour(self) -> int:
        return self.fields[3]

    @property
    def tm_min(self) -> int:
        return self.fields[4]

    @property
    def tm_sec(self) -> int:
        return self.fields[5]

    @property
    def tm_wday(self) -> int:
        return self.fields[6]

    @property
    def tm_yday(self) -> int:
        return self.fields[7]

    @property
    def tm_isdst(self) -> int:
        return self.fields[8]

    @property
    def tm_zone(self) -> str | None:
        return self.zone

    @property
    def tm_gmtoff(self) -> int | None:
        return self.offset

    def __len__(self) -> int:
        return 9

    def __getitem__(self, at: int) -> int:
        return self.fields[at]

    def __iter__(self) -> Iterator[int]:
        for at in range(9):
            yield self.fields[at]

    def __eq__(self, other: Self) -> bool:
        return self.fields == other.fields

    def __lt__(self, other: Self) -> bool:
        return self.fields < other.fields

    def __le__(self, other: Self) -> bool:
        return self.fields <= other.fields

    def __repr__(self) -> str:
        shown = ", ".join([f"tm_{name}={field}" for name, field in zip(NAMES, self.fields)])
        return f"time.struct_time({shown})"


def time() -> float:
    return clock_ticks(0) / SECOND


def time_ns() -> int:
    return clock_ticks(0)


def monotonic() -> float:
    return clock_ticks(1) / SECOND


def monotonic_ns() -> int:
    return clock_ticks(1)


def perf_counter() -> float:
    return clock_ticks(1) / SECOND


def perf_counter_ns() -> int:
    return clock_ticks(1)


def process_time() -> float:
    return clock_ticks(2) / SECOND


def process_time_ns() -> int:
    return clock_ticks(2)


def thread_time() -> float:
    return clock_ticks(2) / SECOND


def thread_time_ns() -> int:
    return clock_ticks(2)


def sleep(seconds: int | float, /) -> None:
    if seconds != seconds:
        raise ValueError("Invalid value NaN (not a number)")
    if seconds > 9223372036.0 or seconds < -9223372036.0:
        raise OverflowError("timestamp out of range for C PyTime_t")
    if seconds < 0:
        raise ValueError("sleep length must be non-negative")
    until = monotonic() + seconds
    left = float(seconds)
    while True:
        pause(left)
        heed_interrupt()
        left = until - monotonic()
        if left <= 0.0:
            return


def tzset() -> None:
    read_zone()


@property
def timezone() -> int:
    return -zone_names()[0].offset


@property
def altzone() -> int:
    return -zone_names()[1].offset


@property
def daylight() -> int:
    zones = zone_names()
    return 1 if zones[0].offset != zones[1].offset else 0


@property
def tzname() -> tuple[str, str]:
    zones = zone_names()
    return zones[0].zone, zones[1].zone


def whole_seconds(secs: int | float | None) -> int:
    if secs is None:
        return clock_ticks(0) // SECOND
    if isinstance(secs, int):
        return secs
    if secs != secs:
        raise ValueError("Invalid value NaN (not a number)")
    if secs < -9223372036854775808.0 or secs >= 9223372036854775808.0:
        raise OverflowError("timestamp out of range for platform time_t")
    return int(secs // 1.0)


def struct_of(secs: int, is_local: bool) -> struct_time:
    parts = broken(secs, is_local)
    made = struct_time(parts.fields)
    made.zone, made.offset = parts.zone, parts.offset
    return made


def gmtime(secs: int | float | None = None, /) -> struct_time:
    return struct_of(whole_seconds(secs), False)


def localtime(secs: int | float | None = None, /) -> struct_time:
    return struct_of(whole_seconds(secs), True)


def fields_of[T](given: T) -> tuple[int, ...]:
    if isinstance(given, struct_time):
        return given.fields
    return struct_time(tuple(given)).fields


def check(value: int, low: int, high: int, name: str) -> None:
    if value < low or value > high:
        raise ValueError(f"{name} out of range")


def checked(given: tuple[int, ...]) -> tuple[int, ...]:
    for field in given:
        if field > 2147483647:
            raise OverflowError("signed integer is greater than maximum")
        if field < -2147483648:
            raise OverflowError("signed integer is less than minimum")
    year, month, day, hour, minute, second, week_day, year_day, is_dst = [given[at] for at in range(9)]
    check(month, 0, 12, "month")
    check(day, 0, 31, "day of month")
    check(hour, 0, 23, "hour")
    check(minute, 0, 59, "minute")
    check(second, 0, 61, "seconds")
    check(week_day, -1, 2147483647, "day of week")
    check(year_day, 0, 366, "day of year")
    first = max(-1, min(1, is_dst))
    return year, max(month, 1), max(day, 1), hour, minute, second, week_day % 7, max(year_day, 1), first


def mktime[T](t: T, /) -> float:
    return float(seconds_of(fields_of(t)))


def strftime(format: str, /) -> str:
    now = broken(clock_ticks(0) // SECOND, True)
    return formatted(format, now.fields, now.zone, now.offset)


def strftime__2[T](format: str, t: T, /) -> str:
    fields = checked(fields_of(t))
    if isinstance(t, struct_time):
        zone, offset = t.zone, t.offset
        if zone is not None:
            return formatted(format, fields, zone, 0 if offset is None else offset)
    zones = zone_names()
    return formatted(format, fields, (zones[1] if fields[8] > 0 else zones[0]).zone, 0)


def shown(given: tuple[int, ...]) -> str:
    at = checked(given)
    clock = f"{at[3]:02d}:{at[4]:02d}:{at[5]:02d}"
    return f"{DAYS[at[6]][:3]} {MONTHS[at[1] - 1][:3]}{at[2]:3d} {clock} {at[0]}"


def asctime() -> str:
    return shown(localtime().fields)


def asctime__1[T](t: T, /) -> str:
    return shown(fields_of(t))


def ctime(secs: int | float | None = None, /) -> str:
    return shown(localtime(secs).fields)


def strptime(string: str, format: str = "%a %b %d %H:%M:%S %Y", /) -> struct_time:
    at = scanned(string, format)
    days = (at.year, at.month, at.day)
    made = struct_time((*days, at.hour, at.minute, at.second, at.week_day, at.year_day, at.is_dst))
    made.zone, made.offset = at.zone, at.offset
    return made
