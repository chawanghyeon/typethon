from bisect import bisect_right
from typing import NamedTuple, Self

from _days import days_before, days_in_month, is_leap, week_day

from _environ import environ
from _system import FILE, is_kind
from typethon import inout

__all__ = ["Kind", "ZoneInfoNotFoundError", "is_fixed", "kind_at", "kind_in_utc", "year_of", "zone_key", "zone_number", "zone_paths"]

EPOCH = 719163
HOUR = 3600
DAY = 86400


class ZoneInfoNotFoundError(KeyError): ...


class Kind(NamedTuple):
    offset: int
    dst: int
    name: str


class Edge(NamedTuple):
    how: str
    month: int
    week: int
    day: int
    second: int

    def in_year(self, year: int) -> int:
        first = days_before(year) + 1
        if self.how != "M":
            is_later = self.how == "J" and self.day >= 59 and is_leap(year)
            return (first - 1 - EPOCH + self.day + (1 if is_later else 0)) * DAY + self.second
        for month in range(1, self.month):
            first += days_in_month(year, month)
        day = (self.day - (week_day(first) + 1)) % 7 + 1 + (self.week - 1) * 7
        if day > days_in_month(year, self.month):
            day -= 7
        return (first - 1 - EPOCH + day) * DAY + self.second


class Rule(NamedTuple):
    usual: Kind
    summer: Kind
    start: Edge
    end: Edge

    def is_summer(self, second: int, start: int, end: int) -> bool:
        return start <= second and second < end if start < end else not (end <= second and second < start)

    def at(self, second: int, year: int, fold: int) -> Kind:
        start, end = self.start.in_year(year), self.end.in_year(year)
        more = self.summer.offset - self.usual.offset
        if (fold == 1) == (more >= 0):
            end -= more
        else:
            start += more
        return self.summer if self.is_summer(second, start, end) else self.usual

    def in_utc(self, second: int, year: int) -> tuple[Kind, bool]:
        start, end = self.start.in_year(year) - self.usual.offset, self.end.in_year(year) - self.summer.offset
        more = self.summer.offset - self.usual.offset
        again = end if more > 0 else start
        is_again = again <= second and second < again + abs(more)
        return self.summer if self.is_summer(second, start, end) else self.usual, is_again


class Zone:
    def __init__(self, key: str) -> None:
        self.key: str = key
        self.utc: list[int] = []
        self.first: list[int] = []
        self.again: list[int] = []
        self.kinds: list[Kind] = []
        self.places: list[int] = []
        self.before: Kind = Kind(0, 0, "UTC")
        self.after: Kind = Kind(0, 0, "UTC")
        self.rule: Rule | None = None
        self.is_fixed: bool = False


def utc_zone() -> Zone:
    zone = Zone("UTC")
    zone.is_fixed = True
    return zone


ZONES: list[Zone] = [utc_zone()]
NUMBERS: dict[str, int] = {"UTC": 0}


class Text:
    def __init__(self, text: str) -> None:
        self.text: str = text
        self.at: int = 0

    def next(self) -> str:
        return self.text[self.at] if self.at < len(self.text) else ""

    def takes(self: inout[Self], letter: str) -> bool:
        if self.next() != letter:
            return False
        self.at += 1
        return True

    def must(self: inout[Self], is_right: bool) -> None:
        if not is_right:
            raise ValueError(f"{self.text} is not a valid TZ string")

    def name(self: inout[Self]) -> str:
        start = self.at
        if self.takes("<"):
            end = self.text.find(">", start)
            self.must(end > start)
            self.at = end + 1
            return self.text[start + 1 : end]
        while self.next().isalpha():
            self.at += 1
        self.must(self.at > start)
        return self.text[start : self.at]

    def number(self: inout[Self], most: int) -> int:
        start = self.at
        while self.at < start + most and self.next().isdecimal():
            self.at += 1
        self.must(self.at > start)
        return int(self.text[start : self.at])

    def seconds(self: inout[Self]) -> int:
        sign = -1 if self.takes("-") else 1
        self.takes("+")
        made = self.number(3) * HOUR
        if self.takes(":"):
            made += self.number(2) * 60
            if self.takes(":"):
                made += self.number(2)
        return sign * made

    def edge(self: inout[Self]) -> Edge:
        self.must(self.takes(","))
        month, week, how = 0, 0, "n"
        if self.takes("M"):
            how, month = "M", self.number(2)
            self.must(self.takes("."))
            week = self.number(1)
            self.must(self.takes("."))
        elif self.takes("J"):
            how = "J"
        day = self.number(3)
        return Edge(how, month, week, day, self.seconds() if self.takes("/") else 2 * HOUR)


def read_rule(zone: inout[Zone], written: str) -> None:
    text = Text(written)
    name = text.name()
    usual = Kind(-text.seconds(), 0, name)
    if text.next() == "":
        zone.after = usual
        return
    name = text.name()
    offset = usual.offset + HOUR if text.next() == "," else -text.seconds()
    start = text.edge()
    zone.rule = Rule(usual, Kind(offset, offset - usual.offset, name), start, text.edge())
    text.must(text.next() == "")


def numbers(data: bytes, at: int, count: int, size: int) -> list[int]:
    return [int.from_bytes(data[at + size * one : at + size * one + size], "big", signed=True) for one in range(count)]


def read_block(zone: inout[Zone], data: bytes, start: int, size: int) -> int:
    counts = numbers(data, start + 20, 6, 4)
    leaps, times, kinds, letters = counts[2], counts[3], counts[4], counts[5]
    places = start + 44 + times * size
    rows = places + times
    names = rows + kinds * 6
    end = names + letters + leaps * (size + 4) + counts[1] + counts[0]
    if size == 4 and data[start + 4] > 0:
        return end
    zone.utc = numbers(data, start + 44, times, size)
    zone.places = [data[places + one] for one in range(times)]
    read_kinds(zone, [data[rows + 6 * one : rows + 6 * one + 6] for one in range(kinds)], data[names : names + letters])
    return end


def read_kinds(zone: inout[Zone], rows: list[bytes], letters: bytes) -> None:
    offsets = [int.from_bytes(row[:4], "big", signed=True) for row in rows]
    is_summer = [row[4] != 0 for row in rows]
    more = summer_parts(zone.places, offsets, is_summer)
    for at, row in enumerate(rows):
        name = letters[row[5] : letters.index(b"\0", row[5])].decode()
        zone.kinds.append(Kind(offsets[at], more[at], name))
    usual = [at for at, summer in enumerate(is_summer) if not summer]
    if len(usual) > 0:
        zone.before = zone.kinds[usual[0]]
    elif len(zone.places) > 0:
        zone.before = zone.kinds[zone.places[0]]
    if len(zone.kinds) > 0:
        zone.after = zone.kinds[zone.places[-1] if len(zone.places) > 0 else -1]


def summer_part(places: list[int], offsets: list[int], is_summer: list[bool], at: int) -> int:
    own, before = places[at], places[at - 1]
    if not is_summer[before] and offsets[own] != offsets[before]:
        return offsets[own] - offsets[before]
    if own < len(offsets) - 1 and at + 1 < len(places) and not is_summer[places[at + 1]]:
        return offsets[own] - offsets[places[at + 1]]
    return 0


def summer_parts(places: list[int], offsets: list[int], is_summer: list[bool]) -> list[int]:
    made = [0 for _ in offsets]
    for at in range(1, len(places)):
        own = places[at]
        if is_summer[own] and made[own] == 0:
            made[own] = summer_part(places, offsets, is_summer, at)
    return [HOUR if part == 0 and summer else part for part, summer in zip(made, is_summer)]


def note_walls(zone: inout[Zone]) -> None:
    kinds = zone.kinds
    last = kinds[0].offset if len(kinds) > 0 else 0
    for second, place in zip(zone.utc, zone.places):
        now = kinds[place].offset
        zone.first.append(second + max(last, now))
        zone.again.append(second + min(last, now))
        last = now


def zone_of(key: str, data: bytes) -> Zone:
    zone = Zone(key)
    if data[:4] != b"TZif":
        raise ValueError("Invalid TZif file: magic not found")
    end = read_block(zone, data, 0, 4)
    if data[4] > 0:
        end = read_block(zone, data, end, 8)
        written = data[end + 1 : data.index(b"\n", end + 1)].decode()
        if written != "":
            read_rule(zone, written)
    note_walls(zone)
    zone.is_fixed = zone.rule is None and all([kind == zone.after for kind in zone.kinds])
    return zone


def zone_paths() -> list[str]:
    if "PYTHONTZPATH" in environ:
        return [path for path in environ["PYTHONTZPATH"].split(":") if path.startswith("/")]
    return ["/usr/share/zoneinfo", "/usr/lib/zoneinfo", "/usr/share/lib/zoneinfo", "/etc/zoneinfo"]


def check_key(key: str) -> None:
    if key.startswith("/"):
        raise ValueError(f"ZoneInfo keys may not be absolute paths, got: {key}")
    parts = key.split("/")
    if "" in parts or "." in parts or ".." in parts[1:]:
        raise ValueError(f"ZoneInfo keys must be normalized relative paths, got: {key}")
    if parts[0] == "..":
        raise ValueError(f"ZoneInfo keys must refer to subdirectories of TZPATH, got: {key}")


def zone_number(key: str) -> int:
    global NUMBERS, ZONES
    known = NUMBERS.get(key, -1)
    if known >= 0:
        return known
    check_key(key)
    for folder in zone_paths():
        path = f"{folder}/{key}"
        if "\0" not in path and is_kind(path, FILE, True):
            with open(path, "rb") as file:
                ZONES.append(zone_of(key, file.read()))
            NUMBERS[key] = len(ZONES) - 1
            return len(ZONES) - 1
    raise ZoneInfoNotFoundError(f"No time zone found with key {key}")


def zone_key(number: int) -> str:
    return ZONES[number].key


def is_fixed(number: int) -> bool:
    return ZONES[number].is_fixed


def year_of(second: int) -> int:
    days = second // DAY + EPOCH + 305
    era = days // 146097
    in_era = days % 146097
    of_era = (in_era - in_era // 1460 + in_era // 36524 - in_era // 146096) // 365
    in_year = in_era - (365 * of_era + of_era // 4 - of_era // 100)
    return era * 400 + of_era + (1 if in_year >= 306 else 0)


def kind_at(number: int, second: int, fold: int) -> Kind:
    zone = ZONES[number]
    walls = zone.again if fold == 1 else zone.first
    count = len(walls)
    if count > 0 and second < walls[0]:
        return zone.before
    if count == 0 or second > walls[-1]:
        rule = zone.rule
        return zone.after if rule is None else rule.at(second, year_of(second), fold)
    return zone.kinds[zone.places[bisect_right(walls, second) - 1]]


def kind_in_utc(number: int, second: int) -> tuple[Kind, bool]:
    zone = ZONES[number]
    count = len(zone.utc)
    if count > 0 and second < zone.utc[0]:
        return zone.before, False
    if count == 0 or second > zone.utc[-1]:
        rule = zone.rule
        if rule is not None:
            return rule.in_utc(second, year_of(second))
        if count == 0:
            return zone.after, False
    at = bisect_right(zone.utc, second)
    now = zone.kinds[zone.places[at - 1]]
    last = zone.before if at < 2 else zone.kinds[zone.places[at - 2]]
    return now, last.offset - now.offset > second - zone.utc[at - 1]
