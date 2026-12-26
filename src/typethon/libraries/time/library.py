from typethon.libraries.entries import SYSTEM, arg, entries, entry, passed, waiting
from typethon.libraries.time.forms import MEMBERS, MODULE, lower_time
from typethon.middle.library import Header, Library, Phase, Stage
from typethon.middle.limits import AS_SYSTEM
from typethon.middle.natives import Signatures, native_table
from typethon.middle.types import BOOL, FLOAT, INT, NONE, STR

TABLE = {
    "time.time": entry(FLOAT, "tt_time_seconds(CLOCK_REALTIME)"),
    "time.time_ns": entry(INT, "tt_time_nanos(CLOCK_REALTIME)"),
    "time.perf_counter": entry(FLOAT, "tt_time_seconds(CLOCK_MONOTONIC)"),
    "time.perf_counter_ns": entry(INT, "tt_time_nanos(CLOCK_MONOTONIC)"),
    "time.monotonic": entry(FLOAT, "tt_time_seconds(CLOCK_MONOTONIC)"),
    "time.monotonic_ns": entry(INT, "tt_time_nanos(CLOCK_MONOTONIC)"),
    "time.sleep": waiting(entry(NONE, "tt_time_sleep({0}, {line})", arg("secs", INT, FLOAT))),
    "time.strftime": entry(STR, "tt_time_strftime({0}, {line})", passed("format")),
    "time.tzset": entry(NONE, "tzset()"),
}
BROKEN = "time/struct_time.h"
CALLS: Signatures = {
    "tm_break": ((INT, BOOL), NONE),
    "tm_part": ((INT,), INT),
    "tm_zone": ((), STR),
    "tm_put": ((INT, INT), NONE),
    "tm_make": ((), FLOAT),
    "tm_format": ((AS_SYSTEM, AS_SYSTEM, INT, BOOL), STR),
}
LIBRARY = Library(
    name=MODULE,
    module=True,
    natives=native_table(CALLS, (BROKEN,)),
    derived=entries(TABLE),
    headers=(Header(BROKEN, needs=(SYSTEM,)),),
    rewritten={MODULE: MEMBERS},
    stages=(Stage(Phase.DECORATED, lambda tree, given: lower_time(tree, given.errors)),),
    writes=("_time_*",),
)
