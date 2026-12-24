from typethon.libraries.datetime.calls import constructor, methods, statics
from typethon.libraries.datetime.emit import DEFINED, defined
from typethon.libraries.datetime.names import EXPORTS, settle
from typethon.libraries.datetime.table import OWN
from typethon.libraries.datetime.type import ISOCALENDAR, TZINFO, ZONE_CLASS, ZONEINFO
from typethon.middle.library import Errors, Library

ZONE_ERROR = "ZoneInfoNotFoundError"
MARKS = ("tt_N_date", "tt_N_time", "tt_N_IsoCalendarDate", "tt_N_ZoneInfo")
HEADERS = ("time/zoneinfo.h", "time/datetime.h", "time/datetime_text.h")

DATETIME = Library(
    name="datetime",
    names=EXPORTS,
    module=True,
    scoped=True,
    types=(*OWN.values(), TZINFO),
    functions={name: constructor(name) for name in OWN},
    methods=methods([*OWN, TZINFO.name, ISOCALENDAR.name, ZONE_CLASS]),
    classes={name: statics(name) for name in OWN},
    derived={op: defined(op) for op in DEFINED},
    settle=settle,
    headers=dict.fromkeys(HEADERS, MARKS),
)
ZONES = Library(
    name="zoneinfo",
    packages=("zoneinfo",),
    names=frozenset((ZONE_CLASS, ZONE_ERROR)),
    scoped=True,
    types=(ZONEINFO,),
    errors=Errors({ZONE_ERROR: ("KeyError",)}, after="AttributeError"),
    functions={ZONE_CLASS: constructor(ZONE_CLASS)},
    classes={ZONE_CLASS: {}},
)
