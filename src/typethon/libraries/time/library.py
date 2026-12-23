from typethon.libraries.entries import arg, entries, entry
from typethon.middle.library import Library
from typethon.middle.types import FLOAT, INT, NONE, STR

TABLE = {
    "time.time": entry(FLOAT, "tt_time_seconds(CLOCK_REALTIME)"),
    "time.time_ns": entry(INT, "tt_time_nanos(CLOCK_REALTIME)"),
    "time.perf_counter": entry(FLOAT, "tt_time_seconds(CLOCK_MONOTONIC)"),
    "time.perf_counter_ns": entry(INT, "tt_time_nanos(CLOCK_MONOTONIC)"),
    "time.monotonic": entry(FLOAT, "tt_time_seconds(CLOCK_MONOTONIC)"),
    "time.monotonic_ns": entry(INT, "tt_time_nanos(CLOCK_MONOTONIC)"),
    "time.sleep": entry(NONE, "tt_time_sleep({0}, {line})", arg("secs", INT, FLOAT)),
    "time.strftime": entry(STR, "tt_time_strftime({0}, {line})", arg("format", STR)),
}
LIBRARY = Library(
    name="time",
    module=True,
    derived=entries(TABLE),
)
