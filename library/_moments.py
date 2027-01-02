from typing import ClassVar, NamedTuple, Self

from _clock import broken, clock_ticks, formatted, local_offset
from _days import date_of, days_before, iso_start, ordinal_of, week_day
from _isotimes import in_week, offset_text, put_two, read_date, read_time, separator_in, time_text
from _spans import DAY, number_in, python_class, span_of, timedelta
from _strptime import DAYS, MONTHS, scanned
from _zones import Kind, is_fixed, kind_at, kind_in_utc, year_of, zone_key, zone_number
from time import struct_time
from typethon import inout

__all__ = ["MAXYEAR", "MINYEAR", "UTC", "IsoCalendarDate", "ZoneInfo", "date", "datetime", "time", "timezone", "tzinfo"]

MINYEAR = 1
MAXYEAR = 9999
SECOND = 1000000
HALF_DAY = 43200
DAY_SECONDS = 86400
EPOCH = 719163
EPOCH_SECONDS = 719162 * DAY_SECONDS
LAST = 3652059
KEPT = -9223372036854775807
NAIVE = 0
UNNAMED = 1
FIRST_ZONE = 2
PERCENT = 37
SHORT_DAYS = "MonTueWedThuFriSatSun"
SHORT_MONTHS = "JanFebMarAprMayJunJulAugSepOctNovDec"

NAMES: list[str] = []
NAMED: dict[str, int] = {}


class IsoCalendarDate(NamedTuple):
    year: int
    week: int
    weekday: int

    def __repr__(self) -> str:
        return f"datetime.IsoCalendarDate(year={self.year}, week={self.week}, weekday={self.weekday})"


def code_named(name: str) -> int:
    global NAMED, NAMES
    known = NAMED.get(name, 0)
    if known == 0:
        NAMES.append(name)
        known = -len(NAMES)
        NAMED[name] = known
    return known


def offset_at(zone: int, offset: int, wall: int, fold: int) -> int:
    if zone < FIRST_ZONE:
        return offset
    return kind_at(zone - FIRST_ZONE, wall // SECOND - EPOCH_SECONDS, fold).offset * SECOND


def name_of(zone: int, offset: int) -> str:
    if zone < 0:
        return NAMES[-zone - 1]
    if offset == 0:
        return "UTC"
    out = TextMaker()
    out.add("UTC")
    offset_text(out, offset, ":")
    return out.whole()


def zone_of(zone: int, offset: int) -> "tzinfo | None":
    if zone == NAIVE:
        return None
    if zone < FIRST_ZONE:
        return fixed_zone(zone, offset)
    made = ZONE
    made.number = zone - FIRST_ZONE
    return made


def code_of(given: "tzinfo | None") -> tuple[int, int]:
    if given is None:
        return NAIVE, 0
    if isinstance(given, timezone):
        return given.code, given.shift
    return given.number + FIRST_ZONE, 0


def fixed_zone(code: int, offset: int) -> "timezone":
    if offset <= -DAY or offset >= DAY:
        limits = "strictly between -timedelta(hours=24) and timedelta(hours=24)"
        raise ValueError(f"offset must be a timedelta {limits}, not {span_of(offset)!r}")
    made = BLANK
    made.code, made.shift = code, offset
    return made


def asked_outside(of: PackageObject, name: str) -> PackageObject:
    return package_call(package_read(of, name), [package_of_none()], "")


def put_year(out: inout[TextMaker], year: int) -> None:
    put_two(out, year // 100)
    put_two(out, year % 100)


def put_byte(out: inout[TextMaker], byte: int) -> None:
    out.add_byte(byte)
    if byte & 192 == 128:
        out.letters -= 1


def put_short(out: inout[TextMaker], names: str, number: int) -> None:
    at = number * 3
    out.add_two(raw_text_byte(names, at), raw_text_byte(names, at + 1))
    out.add_byte(raw_text_byte(names, at + 2))


def put_date(out: inout[TextMaker], ordinal: int) -> None:
    year, month, day = date_of(ordinal)
    put_year(out, year)
    out.add_byte(45)
    put_two(out, month)
    out.add_byte(45)
    put_two(out, day)


def micros_of(hour: int, minute: int, second: int, microsecond: int) -> int:
    if hour < 0 or hour > 23:
        raise ValueError(f"hour must be in 0..23, not {hour}")
    if minute < 0 or minute > 59:
        raise ValueError(f"minute must be in 0..59, not {minute}")
    if second < 0 or second > 59:
        raise ValueError(f"second must be in 0..59, not {second}")
    if microsecond < 0 or microsecond > 999999:
        raise ValueError(f"microsecond must be in 0..999999, not {microsecond}")
    return ((hour * 60 + minute) * 60 + second) * SECOND + microsecond


def must_be_fold(fold: int) -> None:
    if fold != 0 and fold != 1:
        raise ValueError(f"fold must be either 0 or 1, not {fold}")


def either(given: int, own: int) -> int:
    return own if given == KEPT else given


def iso_of(ordinal: int) -> IsoCalendarDate:
    year, _, _ = date_of(ordinal)
    start = iso_start(year)
    if ordinal < start:
        year -= 1
        start = iso_start(year)
    elif ordinal - start >= 364 and ordinal >= iso_start(year + 1):
        year += 1
        start = iso_start(year)
    return IsoCalendarDate(year, (ordinal - start) // 7 + 1, week_day(ordinal) + 1)


def fields_of(ordinal: int, seconds: int, dst: int) -> tuple[int, ...]:
    year, month, day = date_of(ordinal)
    of_year = ordinal - days_before(year)
    clock = (seconds // 3600, seconds // 60 % 60, seconds % 60)
    return (year, month, day, clock[0], clock[1], clock[2], week_day(ordinal), of_year, dst)


def day_text(ordinal: int, seconds: int) -> str:
    _, month, day = date_of(ordinal)
    clock = f"{seconds // 3600:02d}:{seconds // 60 % 60:02d}:{seconds % 60:02d}"
    return f"{DAYS[week_day(ordinal)][:3]} {MONTHS[month - 1][:3]} {day:2d} {clock} {date_of(ordinal)[0]:04d}"


class Shown(NamedTuple):
    ordinal: int
    micros: int
    offset: int | None
    name: str | None

    def put_offset(self, out: inout[TextMaker], between: str) -> None:
        offset = self.offset
        if offset is not None:
            offset_text(out, offset, between)

    def put(self, out: inout[TextMaker], letter: int, parts: tuple[int, int, int]) -> bool:
        seconds = self.micros // SECOND
        if letter == ord("H"):
            put_two(out, seconds // 3600)
        elif letter == ord("M"):
            put_two(out, seconds // 60 % 60)
        elif letter == ord("S"):
            put_two(out, seconds % 60)
        elif letter == ord("I"):
            put_two(out, (seconds // 3600 + 11) % 12 + 1)
        elif letter == ord("p"):
            out.add("AM" if seconds < 43200 else "PM")
        elif letter == ord("f"):
            out.add(f"{self.micros % SECOND:06d}")
        elif letter == ord("z"):
            self.put_offset(out, "")
        elif letter == ord("Z"):
            out.add((self.name or "").replace("%", "%%"))
        elif letter == ord("F"):
            put_date(out, self.ordinal)
        elif letter == ord("G"):
            put_year(out, iso_of(self.ordinal).year)
        elif letter == ord("a"):
            put_short(out, SHORT_DAYS, week_day(self.ordinal))
        elif letter == ord("A"):
            out.add(DAYS[week_day(self.ordinal)])
        else:
            return self.put_day(out, letter, parts)
        return True

    def put_day(self, out: inout[TextMaker], letter: int, parts: tuple[int, int, int]) -> bool:
        year, month, day = parts
        if letter == ord("d"):
            put_two(out, day)
        elif letter == ord("m"):
            put_two(out, month)
        elif letter == ord("Y"):
            put_year(out, year)
        elif letter == ord("y"):
            put_two(out, year % 100)
        elif letter == ord("C"):
            put_two(out, year // 100)
        elif letter == ord("b"):
            put_short(out, SHORT_MONTHS, month - 1)
        elif letter == ord("B"):
            out.add(MONTHS[month - 1])
        elif letter == ord("j"):
            of_year = self.ordinal - days_before(year)
            out.add_byte(48 + of_year // 100)
            put_two(out, of_year % 100)
        else:
            return False
        return True

    def text(self, format: str) -> str:
        out = TextMaker()
        at, size = 0, raw_text_bytes(format)
        parts = date_of(self.ordinal)
        while at < size:
            letter = raw_text_byte(format, at)
            at += 1
            if letter != PERCENT or at >= size:
                put_byte(out, letter)
                continue
            letter = raw_text_byte(format, at)
            at += 1
            if letter == ord(":") and at < size and raw_text_byte(format, at) == ord("z"):
                self.put_offset(out, ":")
                at += 1
            elif not self.put(out, letter, parts):
                out.add_byte(PERCENT)
                put_byte(out, letter)
        made = out.done()
        if "%" not in made:
            return made
        fields = fields_of(self.ordinal, self.micros // SECOND, -1)
        return formatted(made, fields, self.name or "", (self.offset or 0) // SECOND)


def must_be_year(second: int) -> None:
    if second < -EPOCH_SECONDS or second >= LAST * DAY_SECONDS - EPOCH_SECONDS:
        broken(second, False)
        raise ValueError(f"year must be in 1..9999, not {year_of(second)}")


def parted(timestamp: int | float) -> tuple[int, int]:
    if isinstance(timestamp, int):
        return timestamp, 0
    if timestamp != timestamp:
        raise ValueError("Invalid value NaN (not a number)")
    if timestamp >= 9.2e18 or timestamp <= -9.2e18:
        raise OverflowError("timestamp out of range for platform time_t")
    whole = int(timestamp)
    micros = round((timestamp - float(whole)) * 1e6)
    return whole + micros // SECOND, micros % SECOND


def local_wall(second: int) -> int:
    return second + local_offset(second)


def since_epoch(wall: int, fold: int) -> int:
    far = -DAY_SECONDS if fold == 0 else DAY_SECONDS
    first = local_wall(wall) - wall
    one = wall - first
    found = local_wall(one)
    if found == wall:
        then = one + far
        other = local_wall(then) - then
        if first == other:
            return one
    else:
        other = found - one
    two = wall - other
    if local_wall(two) == wall:
        return two
    if found == wall:
        return one
    return max(one, two) if fold == 0 else min(one, two)


def instant_of(wall: int, fold: int) -> int:
    made = since_epoch(wall, fold)
    other = since_epoch(wall, 1 - fold)
    return other if other != made and (other > made) == (fold == 1) else made


@handle
class timezone:  # noqa: N801
    utc: ClassVar["timezone"] = timezone(timedelta(0))
    min: ClassVar["timezone"] = timezone(timedelta(0, -86340))
    max: ClassVar["timezone"] = timezone(timedelta(0, 86340))

    def __init__(self, offset: timedelta, name: str | None = None) -> None:
        self.code: int = UNNAMED
        self.shift: int = 0
        days = offset.whole
        if days != 0 and days != -1 or days == -1 and offset.rest == 0:
            limits = "strictly between -timedelta(hours=24) and timedelta(hours=24)"
            raise ValueError(f"offset must be a timedelta {limits}, not {offset!r}")
        self.shift = days * DAY + offset.rest
        if name is not None:
            self.code = code_named(name)

    def utcoffset(self, dt: "datetime | None") -> timedelta:
        return span_of(self.shift)

    def tzname(self, dt: "datetime | None") -> str:
        return name_of(self.code, self.shift)

    def dst(self, dt: "datetime | None") -> None:
        return None

    def fromutc(self, dt: "datetime") -> "datetime":
        if dt.zone == NAIVE or dt.zone >= FIRST_ZONE or dt.offset != self.shift:
            raise ValueError("fromutc: dt.tzinfo is not self")
        return dt + span_of(self.shift)

    def __eq__(self, other: "timezone") -> bool:
        return self.shift == other.shift

    def __hash__(self) -> int:
        return hash(self.shift)

    def __str__(self) -> str:
        return name_of(self.code, self.shift)

    def __repr__(self) -> str:
        if self.code < 0:
            return f"datetime.timezone({span_of(self.shift)!r}, {NAMES[-self.code - 1]!r})"
        return "datetime.timezone.utc" if self.shift == 0 else f"datetime.timezone({span_of(self.shift)!r})"

    @inner
    def sent_out(self) -> PackageObject:
        if self.code == UNNAMED and self.shift == 0:
            return package_read(python_class("timezone"), "utc")
        parts = [span_of(self.shift).sent_out()]
        if self.code < 0:
            parts.append(package_of_str(NAMES[-self.code - 1]))
        return package_call(python_class("timezone"), parts, "")

    @inner
    @staticmethod
    def is_outside(of: PackageObject) -> bool:
        return package_is_a(of, python_class("timezone"))

    @inner
    @staticmethod
    def read_in(of: PackageObject, wanted: str) -> "timezone":
        if not timezone.is_outside(of):
            not_expected(of, wanted)
        offset = timedelta.read_in(asked_outside(of, "utcoffset"), "timedelta")
        name = str(asked_outside(of, "tzname"))
        plain = timezone(offset)
        return plain if name == str(plain) else timezone(offset, name)


@handle
class ZoneInfo:
    def __init__(self, key: str) -> None:
        self.number: int = zone_number(key)

    @staticmethod
    def no_cache(key: str) -> "ZoneInfo":
        return ZoneInfo(key)

    @staticmethod
    def clear_cache() -> None:
        return None

    @property
    def key(self) -> str:
        return zone_key(self.number)

    @inner
    def kind(self, dt: "datetime | None") -> Kind | None:
        if dt is None:
            return kind_at(self.number, 0, 0) if is_fixed(self.number) else None
        return kind_at(self.number, dt.wall // SECOND - EPOCH_SECONDS, dt.again)

    def utcoffset(self, dt: "datetime | None") -> timedelta | None:
        kind = self.kind(dt)
        return None if kind is None else span_of(kind.offset * SECOND)

    def dst(self, dt: "datetime | None") -> timedelta | None:
        kind = self.kind(dt)
        return None if kind is None else span_of(kind.dst * SECOND)

    def tzname(self, dt: "datetime | None") -> str | None:
        kind = self.kind(dt)
        return None if kind is None else kind.name

    def fromutc(self, dt: "datetime") -> "datetime":
        if dt.zone != self.number + FIRST_ZONE:
            raise ValueError("fromutc: dt.tzinfo is not self")
        return moment_in(dt.wall, self.number + FIRST_ZONE, 0)

    def __eq__(self, other: "ZoneInfo") -> bool:
        return self.number == other.number

    def __hash__(self) -> int:
        return hash(self.number)

    def __str__(self) -> str:
        return self.key

    def __repr__(self) -> str:
        return f"zoneinfo.ZoneInfo(key={self.key!r})"

    @inner
    def sent_out(self) -> PackageObject:
        return package_call(package_part("zoneinfo", "zoneinfo", "ZoneInfo"), [package_of_str(self.key)], "")

    @inner
    @staticmethod
    def is_outside(of: PackageObject) -> bool:
        return package_is_a(of, package_part("zoneinfo", "zoneinfo", "ZoneInfo"))

    @inner
    @staticmethod
    def read_in(of: PackageObject, wanted: str) -> "ZoneInfo":
        if not ZoneInfo.is_outside(of):
            not_expected(of, wanted)
        return ZoneInfo(str(package_read(of, "key")))


tzinfo = timezone | ZoneInfo


@handle
class date:  # noqa: N801
    min: ClassVar["date"] = date(1, 1, 1)
    max: ClassVar["date"] = date(9999, 12, 31)
    resolution: ClassVar[timedelta] = timedelta(1)

    def __init__(self, year: int, month: int, day: int) -> None:
        self.days: int = ordinal_of(year, month, day)

    @staticmethod
    def today() -> "date":
        return date.fromtimestamp(clock_ticks(0) // 1000000000)

    @staticmethod
    def fromtimestamp(timestamp: int | float) -> "date":
        second, _ = parted(timestamp)
        must_be_year(local_wall(second))
        return day_at(local_wall(second) // DAY_SECONDS + EPOCH)

    @staticmethod
    def fromordinal(ordinal: int) -> "date":
        return day_at(known_day(ordinal))

    @staticmethod
    def fromisoformat(date_string: str) -> "date":
        return day_at(known_day(read_date(date_string, raw_text_bytes(date_string), date_string)))

    @staticmethod
    def fromisocalendar(year: int, week: int, day: int) -> "date":
        return date.fromordinal(in_week(year, week, day))

    @staticmethod
    def strptime(date_string: str, format: str) -> "date":
        found = scanned(date_string, format)
        return date(found.year, found.month, found.day)

    @property
    def year(self) -> int:
        return date_of(self.days)[0]

    @property
    def month(self) -> int:
        return date_of(self.days)[1]

    @property
    def day(self) -> int:
        return date_of(self.days)[2]

    def toordinal(self) -> int:
        return self.days

    def weekday(self) -> int:
        return week_day(self.days)

    def isoweekday(self) -> int:
        return week_day(self.days) + 1

    def isocalendar(self) -> IsoCalendarDate:
        return iso_of(self.days)

    def timetuple(self) -> struct_time:
        return struct_time(fields_of(self.days, 0, -1))

    def ctime(self) -> str:
        return day_text(self.days, 0)

    def replace(self, year: int = KEPT, month: int = KEPT, day: int = KEPT) -> "date":
        own = date_of(self.days)
        return date(either(year, own[0]), either(month, own[1]), either(day, own[2]))

    def isoformat(self) -> str:
        out = TextMaker()
        put_date(out, self.days)
        return out.done()

    def strftime(self, format: str) -> str:
        return Shown(self.days, 0, None, None).text(format)

    def __format__(self, format: str) -> str:
        return self.strftime(format) if format else str(self)

    def __add__(self, other: timedelta) -> "date":
        return day_at(moved(self.days, other.whole))

    def __radd__(self, other: timedelta) -> "date":
        return self + other

    def __sub__(self, other: timedelta) -> "date":
        return day_at(moved(self.days, -other.whole))

    def __rsub__(self, other: "date") -> timedelta:
        return timedelta(other.days - self.days)

    def __eq__(self, other: "date") -> bool:
        return self.days == other.days

    def __lt__(self, other: "date") -> bool:
        return self.days < other.days

    def __le__(self, other: "date") -> bool:
        return self.days <= other.days

    def __hash__(self) -> int:
        return hash(self.days)

    def __str__(self) -> str:
        return self.isoformat()

    def __repr__(self) -> str:
        year, month, day = date_of(self.days)
        return f"datetime.date({year}, {month}, {day})"

    @inner
    def sent_out(self) -> PackageObject:
        year, month, day = date_of(self.days)
        return package_call(python_class("date"), [package_of_int(part) for part in (year, month, day)], "")

    @inner
    @staticmethod
    def is_outside(of: PackageObject) -> bool:
        return package_is_a(of, python_class("date")) and not package_is_a(of, python_class("datetime"))

    @inner
    @staticmethod
    def read_in(of: PackageObject, wanted: str) -> "date":
        if not date.is_outside(of):
            not_expected(of, wanted)
        return date(number_in(of, "year"), number_in(of, "month"), number_in(of, "day"))


def known_day(ordinal: int) -> int:
    if ordinal < 1:
        raise ValueError("ordinal must be >= 1")
    if ordinal > LAST:
        raise ValueError(f"year must be in 1..9999, not {date_of(ordinal)[0]}")
    return ordinal


def moved(ordinal: int, days: int) -> int:
    made = ordinal + days
    if made < 1 or made > LAST:
        raise OverflowError("date value out of range")
    return made


def day_at(ordinal: int) -> date:
    made = FIRST_DAY
    made.days = ordinal
    return made


@handle
class time:  # noqa: N801
    min: ClassVar["time"] = time()
    max: ClassVar["time"] = time(23, 59, 59, 999999)
    resolution: ClassVar[timedelta] = timedelta(0, 0, 1)

    def __init__(
        self,
        hour: int = 0,
        minute: int = 0,
        second: int = 0,
        microsecond: int = 0,
        tzinfo: "tzinfo | None" = None,
        *,
        fold: int = 0,
    ) -> None:
        self.micros: int = micros_of(hour, minute, second, microsecond)
        must_be_fold(fold)
        self.again: int = fold
        self.zone: int = 0
        self.offset: int = 0
        if tzinfo is not None:
            self.zone, self.offset = code_of(tzinfo)

    @staticmethod
    def fromisoformat(time_string: str) -> "time":
        found = read_time(time_string, 1 if time_string.startswith("T") else 0, time_string)
        hour, minute, second, micros = found.parts
        offset = found.offset
        zone = None if offset is None else fixed_zone(UNNAMED, offset)
        return time(hour, minute, second, micros, zone)

    @staticmethod
    def strptime(date_string: str, format: str) -> "time":
        return datetime.strptime(date_string, format).timetz()

    @property
    def hour(self) -> int:
        return self.micros // 3600000000

    @property
    def minute(self) -> int:
        return self.micros // 60000000 % 60

    @property
    def second(self) -> int:
        return self.micros // SECOND % 60

    @property
    def microsecond(self) -> int:
        return self.micros % SECOND

    @property
    def tzinfo(self) -> "tzinfo | None":
        return zone_of(self.zone, self.offset)

    @property
    def fold(self) -> int:
        return self.again

    @inner
    def shift(self) -> int | None:
        if self.zone == NAIVE:
            return None
        if self.zone < FIRST_ZONE:
            return self.offset
        number = self.zone - FIRST_ZONE
        return kind_at(number, 0, 0).offset * SECOND if is_fixed(number) else None

    def utcoffset(self) -> timedelta | None:
        shift = self.shift()
        return None if shift is None else span_of(shift)

    def dst(self) -> timedelta | None:
        zone = self.tzinfo
        return None if zone is None else zone.dst(None)

    def tzname(self) -> str | None:
        zone = self.tzinfo
        return None if zone is None else zone.tzname(None)

    def replace(
        self,
        hour: int = KEPT,
        minute: int = KEPT,
        second: int = KEPT,
        microsecond: int = KEPT,
        *,
        fold: int = KEPT,
    ) -> "time":
        return self.replace__tzinfo(hour, minute, second, microsecond, self.tzinfo, fold=fold)

    def replace__tzinfo(
        self,
        hour: int = KEPT,
        minute: int = KEPT,
        second: int = KEPT,
        microsecond: int = KEPT,
        tzinfo: "tzinfo | None" = None,
        *,
        fold: int = KEPT,
    ) -> "time":
        return time(
            either(hour, self.hour),
            either(minute, self.minute),
            either(second, self.second),
            either(microsecond, self.microsecond),
            tzinfo,
            fold=either(fold, self.again),
        )

    def isoformat(self, timespec: str = "auto") -> str:
        out = TextMaker()
        time_text(out, self.micros, timespec)
        shift = self.shift()
        if shift is not None:
            offset_text(out, shift, ":")
        return out.done()

    def strftime(self, format: str) -> str:
        return Shown(693596, self.micros, self.shift(), self.tzname()).text(format)

    def __format__(self, format: str) -> str:
        return self.strftime(format) if format else str(self)

    @inner
    def ranked(self, other: "time") -> int:
        mine, theirs = self.shift(), other.shift()
        if mine == theirs:
            return self.micros - other.micros
        if mine is None or theirs is None:
            raise TypeError("can't compare offset-naive and offset-aware times")
        return (self.micros - mine // SECOND * SECOND) - (other.micros - theirs // SECOND * SECOND)

    def __eq__(self, other: "time") -> bool:
        if (self.shift() is None) != (other.shift() is None):
            return False
        return self.ranked(other) == 0

    def __lt__(self, other: "time") -> bool:
        return self.ranked(other) < 0

    def __le__(self, other: "time") -> bool:
        return self.ranked(other) <= 0

    def __hash__(self) -> int:
        return hash(self.micros - (self.shift() or 0))

    def __str__(self) -> str:
        return self.isoformat()

    def __repr__(self) -> str:
        parts = f"{self.hour}, {self.minute}"
        if self.second != 0 or self.microsecond != 0:
            parts = f"{parts}, {self.second}"
        if self.microsecond != 0:
            parts = f"{parts}, {self.microsecond}"
        return f"datetime.time({parts}{ending(self.tzinfo, self.again)})"

    @inner
    def sent_out(self) -> PackageObject:
        parts = [package_of_int(part) for part in (self.hour, self.minute, self.second, self.microsecond)]
        parts.append(zone_out(self.tzinfo))
        parts.append(package_of_int(self.again))
        return package_call(python_class("time"), parts, "fold")

    @inner
    @staticmethod
    def is_outside(of: PackageObject) -> bool:
        return package_is_a(of, python_class("time"))

    @inner
    @staticmethod
    def read_in(of: PackageObject, wanted: str) -> "time":
        if not time.is_outside(of):
            not_expected(of, wanted)
        made = time(0, 0, 0, 0, zone_in(package_read(of, "tzinfo")), fold=number_in(of, "fold"))
        made.micros = clock_outside(of)
        return made


def ending(zone: tzinfo | None, fold: int) -> str:
    shown = ", fold=1" if fold == 1 else ""
    return shown if zone is None else f"{shown}, tzinfo={zone!r}"


def clock_outside(of: PackageObject) -> int:
    clock = (number_in(of, "hour") * 60 + number_in(of, "minute")) * 60 + number_in(of, "second")
    return clock * SECOND + number_in(of, "microsecond")


def zone_out(zone: tzinfo | None) -> PackageObject:
    if zone is None:
        return package_of_none()
    return zone.sent_out()


def zone_in(of: PackageObject) -> tzinfo | None:
    if package_is_kind(of, 0):
        return None
    if timezone.is_outside(of):
        return timezone.read_in(of, "timezone")
    return ZoneInfo.read_in(of, "timezone | ZoneInfo | None")


@handle
class datetime:  # noqa: N801
    min: ClassVar["datetime"] = datetime(1, 1, 1)
    max: ClassVar["datetime"] = datetime(9999, 12, 31, 23, 59, 59, 999999)
    resolution: ClassVar[timedelta] = timedelta(0, 0, 1)

    def __init__(
        self,
        year: int,
        month: int,
        day: int,
        hour: int = 0,
        minute: int = 0,
        second: int = 0,
        microsecond: int = 0,
        tzinfo: "tzinfo | None" = None,
        *,
        fold: int = 0,
    ) -> None:
        days = ordinal_of(year, month, day) - 1
        self.wall: int = days * DAY + micros_of(hour, minute, second, microsecond)
        must_be_fold(fold)
        self.again: int = fold
        self.zone: int = 0
        self.offset: int = 0
        if tzinfo is not None:
            self.zone, self.offset = code_of(tzinfo)
            self.offset = offset_at(self.zone, self.offset, self.wall, fold)

    @staticmethod
    def now(tz: "tzinfo | None" = None) -> "datetime":
        ticks = clock_ticks(0) // 1000
        return at_second(ticks // SECOND, ticks % SECOND, tz)

    @staticmethod
    def today() -> "datetime":
        return datetime.now()

    @staticmethod
    def utcnow() -> "datetime":
        return moment(clock_ticks(0) // 1000 + EPOCH_SECONDS * SECOND, 0, NAIVE, 0)

    @staticmethod
    def fromtimestamp(timestamp: int | float, tz: "tzinfo | None" = None) -> "datetime":
        second, micros = parted(timestamp)
        return at_second(second, micros, tz)

    @staticmethod
    def utcfromtimestamp(timestamp: int | float) -> "datetime":
        second, micros = parted(timestamp)
        must_be_year(second)
        return moment((second + EPOCH_SECONDS) * SECOND + micros, 0, NAIVE, 0)

    @staticmethod
    def fromordinal(ordinal: int) -> "datetime":
        return moment((known_day(ordinal) - 1) * DAY, 0, NAIVE, 0)

    @staticmethod
    def fromisocalendar(year: int, week: int, day: int) -> "datetime":
        return datetime.fromordinal(in_week(year, week, day))

    @staticmethod
    def combine(date: "date", time: "time") -> "datetime":
        return moment((date.days - 1) * DAY + time.micros, time.again, time.zone, time.offset)

    @staticmethod
    def combine__3(date: "date", time: "time", tzinfo: "tzinfo | None") -> "datetime":
        return datetime.combine__tzinfo(date, time, tzinfo)

    @staticmethod
    def combine__tzinfo(date: "date", time: "time", tzinfo: "tzinfo | None") -> "datetime":
        zone, offset = code_of(tzinfo)
        return moment((date.days - 1) * DAY + time.micros, time.again, zone, offset)

    @staticmethod
    def fromisoformat(date_string: str) -> "datetime":
        size = raw_text_bytes(date_string)
        if size < 7:
            raise ValueError(f"Invalid isoformat string: {date_string!r}")
        end = min(separator_in(date_string), size)
        day = known_day(read_date(date_string, end, date_string))
        if end == size:
            return moment((day - 1) * DAY, 0, NAIVE, 0)
        end += 1
        while end < size and raw_text_byte(date_string, end) & 0xC0 == 0x80:
            end += 1
        found = read_time(date_string, end, date_string)
        hour, minute, second, micros = found.parts
        if hour == 24:
            raise ValueError("minute, second, and microsecond must be 0 when hour is 24")
        wall = (day - 1 + (1 if found.is_next else 0)) * DAY + micros_of(hour, minute, second, micros)
        if wall >= LAST * DAY:
            raise ValueError("year must be in 1..9999, not 10000")
        offset = found.offset
        if offset is None:
            return moment(wall, 0, NAIVE, 0)
        return moment(wall, 0, UNNAMED, fixed_zone(UNNAMED, offset).shift)

    @staticmethod
    def strptime(date_string: str, format: str) -> "datetime":
        found = scanned(date_string, format)
        offset, name = found.offset, found.zone
        made = datetime(
            found.year, found.month, found.day, found.hour, found.minute, found.second, found.fraction
        )
        if offset is None:
            return made
        shift = offset * SECOND + found.offset_fraction
        code = UNNAMED if name is None else code_named(name)
        return moment(made.wall, 0, code, fixed_zone(code, shift).shift)

    @property
    def year(self) -> int:
        return date_of(self.wall // DAY + 1)[0]

    @property
    def month(self) -> int:
        return date_of(self.wall // DAY + 1)[1]

    @property
    def day(self) -> int:
        return date_of(self.wall // DAY + 1)[2]

    @property
    def hour(self) -> int:
        return self.wall // 3600000000 % 24

    @property
    def minute(self) -> int:
        return self.wall // 60000000 % 60

    @property
    def second(self) -> int:
        return self.wall // SECOND % 60

    @property
    def microsecond(self) -> int:
        return self.wall % SECOND

    @property
    def tzinfo(self) -> "tzinfo | None":
        return zone_of(self.zone, self.offset)

    @property
    def fold(self) -> int:
        return self.again

    def date(self) -> "date":
        return day_at(self.wall // DAY + 1)

    def time(self) -> "time":
        made = MIDNIGHT
        made.micros, made.again = self.wall % DAY, self.again
        return made

    def timetz(self) -> "time":
        made = self.time()
        made.zone = self.zone
        if self.zone < FIRST_ZONE:
            made.offset = self.offset
        return made

    def utcoffset(self) -> timedelta | None:
        return None if self.zone == NAIVE else span_of(self.offset)

    def dst(self) -> timedelta | None:
        if self.zone < FIRST_ZONE:
            return None
        return span_of(self.kind().dst * SECOND)

    @inner
    def kind(self) -> Kind:
        return kind_at(self.zone - FIRST_ZONE, self.wall // SECOND - EPOCH_SECONDS, self.again)

    def tzname(self) -> str | None:
        if self.zone == NAIVE:
            return None
        return self.kind().name if self.zone >= FIRST_ZONE else name_of(self.zone, self.offset)

    def toordinal(self) -> int:
        return self.wall // DAY + 1

    def weekday(self) -> int:
        return week_day(self.wall // DAY + 1)

    def isoweekday(self) -> int:
        return week_day(self.wall // DAY + 1) + 1

    def isocalendar(self) -> IsoCalendarDate:
        return iso_of(self.wall // DAY + 1)

    def timetuple(self) -> struct_time:
        dst = self.dst()
        flag = -1 if dst is None else 1 if dst else 0
        return struct_time(fields_of(self.wall // DAY + 1, self.wall % DAY // SECOND, flag))

    def utctimetuple(self) -> struct_time:
        utc = self.wall - self.offset
        return struct_time(fields_of(utc // DAY + 1, utc % DAY // SECOND, 0))

    def timestamp(self) -> float:
        if self.zone == NAIVE:
            second = since_epoch(self.wall // SECOND - EPOCH_SECONDS, self.again)
            return float(second) + float(self.wall % SECOND) / 1e6
        return span_of(self.wall - self.offset - EPOCH_SECONDS * SECOND).total_seconds()

    def ctime(self) -> str:
        return day_text(self.wall // DAY + 1, self.wall % DAY // SECOND)

    def astimezone(self, tz: "tzinfo | None" = None) -> "datetime":
        utc = self.wall - self.offset
        if self.zone == NAIVE:
            second = instant_of(self.wall // SECOND - EPOCH_SECONDS, self.again)
            utc = self.wall - local_offset(second) * SECOND
        zone, offset = code_of(tz)
        if tz is None:
            here = broken(utc // SECOND - EPOCH_SECONDS, True)
            zone, offset = code_named(here.zone), here.offset * SECOND
        elif zone == self.zone and (zone >= FIRST_ZONE or offset == self.offset):
            return self
        must_be_wall(utc)
        return moment_in(utc, zone, offset)

    def replace(
        self,
        year: int = KEPT,
        month: int = KEPT,
        day: int = KEPT,
        hour: int = KEPT,
        minute: int = KEPT,
        second: int = KEPT,
        microsecond: int = KEPT,
        *,
        fold: int = KEPT,
    ) -> "datetime":
        zone = self.tzinfo
        return self.replace__tzinfo(year, month, day, hour, minute, second, microsecond, zone, fold=fold)

    def replace__tzinfo(
        self,
        year: int = KEPT,
        month: int = KEPT,
        day: int = KEPT,
        hour: int = KEPT,
        minute: int = KEPT,
        second: int = KEPT,
        microsecond: int = KEPT,
        tzinfo: "tzinfo | None" = None,
        *,
        fold: int = KEPT,
    ) -> "datetime":
        own = date_of(self.wall // DAY + 1)
        return datetime(
            either(year, own[0]),
            either(month, own[1]),
            either(day, own[2]),
            either(hour, self.hour),
            either(minute, self.minute),
            either(second, self.second),
            either(microsecond, self.microsecond),
            tzinfo,
            fold=either(fold, self.again),
        )

    def isoformat(self, sep: str = "T", timespec: str = "auto") -> str:
        if len(sep) != 1:
            raise TypeError("isoformat() argument 1 must be a unicode character, not str")
        out = TextMaker()
        put_date(out, self.wall // DAY + 1)
        out.add(sep)
        time_text(out, self.wall % DAY, timespec)
        if self.zone != NAIVE:
            offset_text(out, self.offset, ":")
        return out.done()

    def strftime(self, format: str) -> str:
        offset = None if self.zone == NAIVE else self.offset
        return Shown(self.wall // DAY + 1, self.wall % DAY, offset, self.tzname()).text(format)

    def __format__(self, format: str) -> str:
        return self.strftime(format) if format else str(self)

    def __add__(self, other: timedelta) -> "datetime":
        return self.later(other.whole, other.rest)

    def __radd__(self, other: timedelta) -> "datetime":
        return self + other

    def __sub__(self, other: timedelta) -> "datetime":
        return self.later(-other.whole, -other.rest)

    @inner
    def later(self, days: int, micros: int) -> "datetime":
        if days > LAST or days < -LAST:
            raise OverflowError("date value out of range")
        wall = self.wall + days * DAY + micros
        must_be_wall(wall)
        return moment(wall, 0, self.zone, self.offset)

    @inner
    def is_beside(self, other: "datetime") -> bool:
        return self.zone == other.zone and (self.zone >= FIRST_ZONE or self.offset == other.offset)

    @inner
    def apart(self, other: "datetime", does: str) -> int:
        if self.is_beside(other):
            return self.wall - other.wall
        if self.zone == NAIVE or other.zone == NAIVE:
            raise TypeError(f"can't {does} offset-naive and offset-aware datetimes")
        return (self.wall - self.offset) - (other.wall - other.offset)

    @inner
    def is_odd(self) -> bool:
        return offset_at(self.zone, self.offset, self.wall, 1 - self.again) != self.offset

    def __rsub__(self, other: "datetime") -> timedelta:
        return span_of(other.apart(self, "subtract"))

    def __eq__(self, other: "datetime") -> bool:
        if self.is_beside(other):
            return self.wall == other.wall
        if self.zone == NAIVE or other.zone == NAIVE or self.is_odd() or other.is_odd():
            return False
        return self.wall - self.offset == other.wall - other.offset

    def __lt__(self, other: "datetime") -> bool:
        return self.apart(other, "compare") < 0

    def __le__(self, other: "datetime") -> bool:
        return self.apart(other, "compare") <= 0

    def __hash__(self) -> int:
        offset = offset_at(self.zone, self.offset, self.wall, 0) if self.again == 1 else self.offset
        return hash(self.wall - offset)

    def __str__(self) -> str:
        return self.isoformat(" ")

    def __repr__(self) -> str:
        year, month, day = date_of(self.wall // DAY + 1)
        parts = f"{year}, {month}, {day}, {self.hour}, {self.minute}"
        if self.second != 0 or self.microsecond != 0:
            parts = f"{parts}, {self.second}"
        if self.microsecond != 0:
            parts = f"{parts}, {self.microsecond}"
        return f"datetime.datetime({parts}{ending(self.tzinfo, self.again)})"

    @inner
    def sent_out(self) -> PackageObject:
        year, month, day = date_of(self.wall // DAY + 1)
        clock = (self.hour, self.minute, self.second, self.microsecond)
        parts = [package_of_int(part) for part in (year, month, day, *clock)]
        parts.append(zone_out(self.tzinfo))
        parts.append(package_of_int(self.again))
        return package_call(python_class("datetime"), parts, "fold")

    @inner
    @staticmethod
    def is_outside(of: PackageObject) -> bool:
        return package_is_a(of, python_class("datetime"))

    @inner
    @staticmethod
    def read_in(of: PackageObject, wanted: str) -> "datetime":
        if not datetime.is_outside(of):
            not_expected(of, wanted)
        days = ordinal_of(number_in(of, "year"), number_in(of, "month"), number_in(of, "day")) - 1
        zone, offset = code_of(zone_in(package_read(of, "tzinfo")))
        return moment(days * DAY + clock_outside(of), number_in(of, "fold"), zone, offset)


def must_be_wall(wall: int) -> None:
    if wall < 0 or wall >= LAST * DAY:
        raise OverflowError("date value out of range")


def moment(wall: int, fold: int, zone: int, offset: int) -> datetime:
    made = START
    made.wall, made.again, made.zone = wall, fold, zone
    made.offset = offset_at(zone, offset, wall, fold)
    return made


def moment_in(utc: int, zone: int, offset: int) -> datetime:
    shift, fold = offset, 0
    if zone >= FIRST_ZONE:
        kind, is_again = kind_in_utc(zone - FIRST_ZONE, utc // SECOND - EPOCH_SECONDS)
        shift, fold = kind.offset * SECOND, 1 if is_again else 0
    must_be_wall(utc + shift)
    made = START
    made.wall, made.again, made.zone, made.offset = utc + shift, fold, zone, shift
    return made


def at_second(second: int, micros: int, tz: tzinfo | None) -> datetime:
    if tz is not None:
        must_be_year(second)
        zone, offset = code_of(tz)
        return moment_in((second + EPOCH_SECONDS) * SECOND + micros, zone, offset)
    wall = local_wall(second)
    must_be_year(wall)
    before = local_wall(second - DAY_SECONDS)
    jump = wall - before - DAY_SECONDS
    is_again = jump < 0 and local_wall(second + jump) == wall
    return moment((wall + EPOCH_SECONDS) * SECOND + micros, 1 if is_again else 0, NAIVE, 0)


BLANK: timezone = timezone(timedelta(0))
ZONE: ZoneInfo = ZoneInfo("UTC")
FIRST_DAY: date = date(1, 1, 1)
MIDNIGHT: time = time()
START: datetime = datetime(1, 1, 1)
UTC: timezone = timezone(timedelta(0))
