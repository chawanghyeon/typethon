from __future__ import annotations

import enum
import time as clock
from collections.abc import Generator
from contextlib import contextmanager
from datetime import UTC, datetime, time, timedelta, timezone
from typing import Self
from zoneinfo import ZoneInfo

from typethon import inout


class Mode(enum.Flag):
    READ = enum.auto()
    WRITE = enum.auto()
    RUN = 4
    ALL = READ | WRITE | RUN


class Quota(Exception):
    def __init__(self, used: int, limit: int) -> None:
        super().__init__(f"{used}/{limit}")
        self.used: int = used
        self.limit: int = limit


class Retry:
    def __init__(self, times: int) -> None:
        self.times: int = times
        self.seen: list[str] = []

    def __enter__(self) -> None:
        pass

    def __exit__(
        self: inout[Self], exc_type: type[BaseException] | None, exc: BaseException | None, tb: object
    ) -> bool | None:
        if exc_type is None:
            return None
        self.seen.append(exc_type.__name__)
        if issubclass(exc_type, (KeyError, IndexError)):
            return self.times > len(self.seen)
        if isinstance(exc, Quota) and exc.used - exc.limit < 5:
            print("over by", exc.used - exc.limit)
            return True
        return None


def grant(table: inout[dict[Mode, list[str]]], mode: Mode, name: str) -> None:
    table.setdefault(mode, []).append(name)


def modes() -> None:
    table: dict[Mode, list[str]] = {}
    grant(table, Mode.READ, "a")
    grant(table, Mode.READ | Mode.WRITE, "b")
    grant(table, Mode.WRITE | Mode.READ, "c")
    grant(table, ~Mode.RUN, "d")
    for mode, names in table.items():
        print(mode.value, names, Mode.READ in mode, bool(mode & Mode.RUN))
    print({Mode.READ, Mode.RUN} == {Mode.RUN, Mode.READ}, Mode.ALL == Mode(7), Mode.READ | Mode(0) == Mode.READ)
    print([m.name for m in Mode], [m.name for m in Mode.ALL])


def notes(n: int) -> None:
    err = Quota(n, 3)
    err.add_note(f"first {n}")
    raise err


@contextmanager
def step(name: str) -> Generator[Retry]:
    retry = Retry(9)
    print("start", name)
    try:
        with retry:
            yield retry
    finally:
        print("stop", name, retry.seen)


def shifts(when: datetime, zone: ZoneInfo | None) -> list[str]:
    opened = datetime.combine(when.date(), time(9, 30), tzinfo=when.tzinfo or UTC)
    closing = datetime(2024, 3, 31, 1, 30, tzinfo=zone or timezone(timedelta(hours=-3)))
    return [opened.isoformat(), closing.isoformat(), str(closing.utcoffset()), str((closing - opened).days)]


def main() -> None:
    modes()
    retry = Retry(3)
    for key in ("a", "b", "c", "d"):
        try:
            with retry:
                print({"a": 1}[key])
        except KeyError as e:
            print("gave up", e, retry.seen)
    for used in (4, 20):
        try:
            with retry:
                raise Quota(used, 3)
        except Quota as e:
            print(e, e.used)
    for n in (4, 6):
        try:
            notes(n)
        except Quota as e:
            print(e, e.__notes__, e.limit)
    with step("one") as r:
        raise IndexError("i")
    with step("two") as r:
        print(r.times)
    madrid = ZoneInfo("Europe/Madrid")
    print(shifts(datetime(2024, 3, 30, 12), None), shifts(datetime(2024, 3, 30, 12, tzinfo=madrid), madrid))
    print(clock.time() > 0)


if __name__ == "__main__":
    main()
