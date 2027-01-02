import os

from _moments import ZoneInfo
from _zones import ZoneInfoNotFoundError, zone_paths

__all__ = ["TZPATH", "ZoneInfo", "ZoneInfoNotFoundError", "available_timezones"]
__lacks__ = {
    "InvalidTZPathWarning": "a folder of `PYTHONTZPATH` that is no absolute path is left out",
    "reset_tzpath": "set `PYTHONTZPATH` before the program starts",
}


@property
def TZPATH() -> tuple[str, ...]:  # noqa: N802
    return tuple(zone_paths())


def is_zone(path: str) -> bool:
    with open(path, "rb") as file:
        return file.read(4) == b"TZif"


def available_timezones() -> set[str]:
    found: set[str] = set()
    for folder in zone_paths():
        for base, folders, files in os.walk(folder):
            if base == folder:
                folders[:] = [name for name in folders if name not in ("posix", "right")]
            for name in files:
                path = f"{base}/{name}"
                if is_zone(path):
                    found.add(path[len(folder) + 1 :])
    found.discard("posixrules")
    return found
