from typethon.codegen.unicode import letter_table
from typethon.libraries.datetime.calls import constructor, methods, statics
from typethon.libraries.datetime.emit import DEFINED, defined
from typethon.libraries.datetime.names import EXPORTS, settle
from typethon.libraries.datetime.table import OWN
from typethon.libraries.datetime.type import ISOCALENDAR, TZINFO, ZONE_CLASS, ZONEINFO
from typethon.libraries.re.regex_compile import case_folds
from typethon.middle.library import Errors, Header, Library

ZONE_ERROR = "ZoneInfoNotFoundError"
ZONE_TABLES, RECORDS, TEXT = "time/zoneinfo.h", "time/datetime.h", "time/datetime_text.h"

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
    constants={"datetime.MINYEAR": 1, "datetime.MAXYEAR": 9999},
    type_headers=dict.fromkeys((*OWN.values(), TZINFO, ISOCALENDAR), (TEXT,)),
    headers=(
        Header(ZONE_TABLES),
        Header(RECORDS, needs=(ZONE_TABLES,)),
        Header(TEXT, needs=(RECORDS,), before=lambda number: [letter_table("tt_dt_letters", case_folds())]),
        Header("json/datetime_json.h", needs=(TEXT, "json/validate.h"), late=True),
    ),
    pure=tuple(f"datetime.{name}" for name in ("date", "datetime", "time", "timedelta", "timezone")),
)
ZONES = Library(
    name="zoneinfo",
    packages=("zoneinfo",),
    names=frozenset((ZONE_CLASS, ZONE_ERROR)),
    scoped=True,
    types=(ZONEINFO,),
    type_headers={ZONEINFO: (TEXT,)},
    errors=Errors({ZONE_ERROR: ("KeyError",)}, after="AttributeError", homes={ZONE_ERROR: "zoneinfo"}),
    functions={ZONE_CLASS: constructor(ZONE_CLASS)},
    classes={ZONE_CLASS: {}},
)
