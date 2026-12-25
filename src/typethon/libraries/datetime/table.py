from dataclasses import dataclass

from typethon.libraries.datetime.type import (
    DATE,
    DATETIME,
    ISOCALENDAR,
    TIME,
    TIMEDELTA,
    TIMEZONE,
    TZINFO,
    ZONE_CLASS,
    ZONEINFO,
)
from typethon.middle.types import FLOAT, INT, STR, OptT, Type

OWN = {t.name: t for t in (DATE, DATETIME, TIME, TIMEDELTA, TIMEZONE)}
CONSTANTS = {
    ("date", "min"),
    ("date", "max"),
    ("datetime", "min"),
    ("datetime", "max"),
    ("time", "min"),
    ("time", "max"),
    ("timedelta", "min"),
    ("timedelta", "max"),
    ("timedelta", "resolution"),
    ("timezone", "utc"),
}
KEEP = -(2**62)
ZONE_PARTS = ("tzkind", "tzkept", "tzvalue")
UNPADDED = frozenset(f"-{c}" for c in "dmyHIMSj")
FORMAT_DIRECTIVES = UNPADDED.union("aAwuWUdebBhmyYHIpMSfjzZGVcxXDTRFnt%")
STRPTIME_DIRECTIVES = frozenset("YymdHIMSjpbBaAfz%")


@dataclass(frozen=True)
class Param:
    name: str
    kind: str
    default: str | None = None


def params(spec: str) -> tuple[Param, ...]:
    found = []
    for part in spec.split():
        head, _, default = part.partition("=")
        name, _, kind = head.partition(":")
        found.append(Param(name, kind, default or None))
    return tuple(found)


@dataclass(frozen=True)
class Signature:
    params: tuple[Param, ...]
    result: Type


def signatures(table: dict[str, tuple[str, Type]]) -> dict[str, Signature]:
    return {name: Signature(params(spec), result) for name, (spec, result) in table.items()}


DATE_ARGS = "year:int month:int day:int"
CLOCK_ARGS = "hour:int=0 minute:int=0 second:int=0 microsecond:int=0 tzinfo:tz=None fold:int=0"
KEPT_DATE = "year:keep month:keep day:keep"
KEPT_CLOCK = "hour:keep minute:keep second:keep microsecond:keep tzinfo:keeptz fold:keep"
DELTA_ARGS = " ".join(f"{n}:number=0" for n in "days seconds microseconds milliseconds minutes hours weeks".split())

CONSTRUCTORS = signatures(
    {
        "date": (DATE_ARGS, DATE),
        "time": (CLOCK_ARGS, TIME),
        "datetime": (f"{DATE_ARGS} {CLOCK_ARGS}", DATETIME),
        "timedelta": (DELTA_ARGS, TIMEDELTA),
        "timezone": ("offset:timedelta", TIMEZONE),
        ZONE_CLASS: ("key:str", ZONEINFO),
    }
)

STATICS = signatures(
    {
        "date.today": ("", DATE),
        "date.fromisoformat": ("date_string:str", DATE),
        "date.fromordinal": ("n:int", DATE),
        "date.fromtimestamp": ("timestamp:number", DATE),
        "date.fromisocalendar": ("year:int week:int day:int", DATE),
        "datetime.now": ("tz:tz=None", DATETIME),
        "datetime.today": ("", DATETIME),
        "datetime.fromisoformat": ("date_string:str", DATETIME),
        "datetime.fromtimestamp": ("timestamp:number tz:tz=None", DATETIME),
        "datetime.fromordinal": ("n:int", DATETIME),
        "datetime.strptime": ("date_string:str format:str", DATETIME),
        "datetime.combine": ("date:date time:time tzinfo:keeptz", DATETIME),
        "time.fromisoformat": ("time_string:str", TIME),
        **{f"{name}.{attr}": ("", OWN[name]) for name, attr in CONSTANTS},
    }
)

REJECTED = {
    "datetime.utcnow": (
        "`datetime.utcnow()` returns a datetime without a time zone, which CPython deprecates since 3.12"
    ),
    "datetime.utcfromtimestamp": "`datetime.utcfromtimestamp()` returns a datetime without a time zone",
}
ADVICE = {
    "datetime.utcnow": "write `datetime.now(timezone.utc)`",
    "datetime.utcfromtimestamp": "write `datetime.fromtimestamp(ts, timezone.utc)`",
}

METHODS = signatures(
    {
        "date.weekday": ("", INT),
        "date.isoweekday": ("", INT),
        "date.isocalendar": ("", ISOCALENDAR),
        "date.toordinal": ("", INT),
        "date.isoformat": ("", STR),
        "date.replace": (KEPT_DATE, DATE),
        "date.strftime": ("format:str", STR),
        "datetime.weekday": ("", INT),
        "datetime.isoweekday": ("", INT),
        "datetime.isocalendar": ("", ISOCALENDAR),
        "datetime.toordinal": ("", INT),
        "datetime.isoformat": ("sep:str='T' timespec:str='auto'", STR),
        "datetime.strftime": ("format:str", STR),
        "datetime.replace": (f"{KEPT_DATE} {KEPT_CLOCK}", DATETIME),
        "datetime.date": ("", DATE),
        "datetime.time": ("", TIME),
        "datetime.timestamp": ("", FLOAT),
        "datetime.astimezone": ("tz:tz=None", DATETIME),
        **{f"{name}.$tzinfo": ("", OptT(TZINFO)) for name in ("datetime", "time")},
        **{f"{name}.${part}": ("", INT) for name in ("datetime", "time") for part in ZONE_PARTS},
        "datetime.utcoffset": ("", OptT(TIMEDELTA)),
        "datetime.dst": ("", OptT(TIMEDELTA)),
        "datetime.tzname": ("", OptT(STR)),
        "time.isoformat": ("timespec:str='auto'", STR),
        "time.strftime": ("format:str", STR),
        "time.replace": (KEPT_CLOCK, TIME),
        "timedelta.total_seconds": ("", FLOAT),
    }
)
