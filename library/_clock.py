from typethon import Raw

__all__ = ["Broken", "broken", "clock_ticks", "formatted", "local_offset", "read_zone", "seconds_of", "zone_names"]

FIELDS = 11


def clock_ticks(which: int) -> int: ...


def clock_break(secs: int, is_local: bool, into: Raw[int]) -> str: ...


def clock_join(fields: Raw[int]) -> int: ...


def clock_format(format: str, fields: Raw[int], zone: str) -> str: ...


def clock_zone() -> bool: ...


class Broken:
    def __init__(self, fields: tuple[int, ...], zone: str, offset: int) -> None:
        self.fields: tuple[int, ...] = fields
        self.zone: str = zone
        self.offset: int = offset


def broken(secs: int, is_local: bool) -> Broken:
    into: Raw[int] = raw_new(FIELDS)
    zone = clock_break(secs, is_local, into)
    fields = tuple([raw_at(into, at) for at in range(9)])
    offset, wrong = raw_at(into, 9), raw_at(into, 10)
    raw_free(into)
    if wrong != 0:
        raise OverflowError("timestamp out of range for platform time_t")
    return Broken(fields, zone, offset)


def laid(fields: tuple[int, ...], offset: int) -> Raw[int]:
    into: Raw[int] = raw_new(FIELDS)
    for at in range(9):
        raw_put(into, at, fields[at])
    raw_put(into, 9, offset)
    raw_put(into, 10, 0)
    return into


def seconds_of(fields: tuple[int, ...]) -> int:
    into = laid(fields, 0)
    made = clock_join(into)
    wrong = raw_at(into, 10)
    raw_free(into)
    if wrong != 0:
        raise OverflowError("mktime argument out of range")
    return made


def formatted(format: str, fields: tuple[int, ...], zone: str, offset: int) -> str:
    into = laid(fields, offset)
    made = [clock_format(part, into, zone) if part else "" for part in format.split("\0")]
    raw_free(into)
    return "\0".join(made)


def read_zone() -> None:
    clock_zone()


def zone_names() -> tuple[Broken, Broken]:
    half = 15778800
    start = clock_ticks(0) // 1000000000 // (2 * half) * (2 * half)
    winter, summer = broken(start, True), broken(start + half, True)
    return (winter, summer) if winter.offset <= summer.offset else (summer, winter)


def local_offset(secs: int) -> int:
    return broken(secs, True).offset
