import sys
from typing import Self

from errno import EAGAIN, EINPROGRESS, EINTR
from typethon import inout

__all__ = [
    "Place",
    "Wire",
    "default_limit",
    "limit_told",
    "net_bind",
    "net_listen",
    "net_option",
    "net_shut",
    "net_told",
    "place_of",
    "set_default_limit",
    "wire_over",
]

LONGEST = 9223372036.0


def net_open(family: int, kind: int, proto: int) -> int: ...


def net_connect(file: int, host: str, parts: Raw[int]) -> int: ...


def net_bind(file: int, host: str, parts: Raw[int]) -> int: ...


def net_listen(file: int, backlog: int) -> int: ...


def net_shut(file: int, how: int) -> int: ...


def net_accept(file: int) -> int: ...


def net_where(file: int, of_peer: bool, parts: Raw[int]) -> str: ...


def net_option(file: int, level: int, name: int, value: int) -> int: ...


def net_told(file: int, level: int, name: int, into: Raw[int]) -> int: ...


def net_take_from(file: int, into: str, room: int, parts: Raw[int]) -> str: ...


def net_give(file: int, data: str, at: int, count: int) -> int: ...


def net_give_to(file: int, data: str, host: str, parts: Raw[int]) -> int: ...


def files_ready(into: Raw[int], count: int, millis: int) -> int: ...


def file_blocks(file: int, blocks: bool) -> int: ...


def monotonic() -> float: ...


class Defaults:
    def __init__(self) -> None:
        self.limit: float | None = None


DEFAULTS: Defaults = Defaults()


def default_limit() -> float | None:
    return DEFAULTS.limit


def set_default_limit(limit: float | None) -> None:
    global DEFAULTS
    DEFAULTS.limit = limit


def limit_told(seconds: int | float | None) -> float | None:
    if seconds is None:
        return None
    limit = float(seconds)
    if limit != limit:
        raise ValueError("Invalid value NaN (not a number)")
    if abs(limit) > LONGEST:
        raise OverflowError("timestamp out of range for platform time_t")
    if limit < 0:
        raise ValueError("Timeout value out of range")
    whole = limit * 1e9
    count = int(whole)
    return (count if count == whole else count + 1) / 1e9


class Place:
    def __init__(self, host: str, family: int, port: int = 0, flow: int = 0, scope: int = 0) -> None:
        self.host: str = host
        self.parts: Raw[int] = raw_new(6)
        for at, part in enumerate((family, port, flow, scope, 0, 0)):
            raw_put(self.parts, at, part)

    def __del__(self: inout[Self]) -> None:
        raw_free(self.parts)

    def at(self, part: int) -> int:
        return raw_at(self.parts, part)


def place_of(file: int, of_peer: bool) -> Place:
    place = Place("", 0)
    place.host = net_where(file, of_peer, place.parts)
    done(min(place.at(0), 0))
    return place


class Link:
    def __init__(self, file: int, limit: float | None) -> None:
        self.file: int = file
        self.limit: float | None = None
        self.start: str = ""
        self.set_limit(limit)

    def __del__(self: inout[Self]) -> None:
        if self.file >= 0:
            file_close(self.file)

    def set_limit(self: inout[Self], limit: float | None) -> None:
        if (limit is None) != (self.limit is None):
            done(file_blocks(self.file, limit is None))
        self.limit = limit

    def until(self) -> float:
        limit = self.limit
        return 0.0 if limit is None else monotonic() + limit

    def waits(self, writes: bool, until: float) -> None:
        pair: Raw[int] = raw_new(2)
        raw_put(pair, 0, self.file)
        raw_put(pair, 1, 2 if writes else 1)
        left = -1 if self.limit is None else max(int((until - monotonic()) * 1000) + 1, 0)
        found = files_ready(pair, 2, left)
        raw_free(pair)
        if done(found) == 0:
            raise TimeoutError("timed out")

    def again(self, code: int, writes: bool, until: float) -> None:
        limit = self.limit
        if code != -EAGAIN or limit is None or limit == 0.0:
            done(code)
        self.waits(writes, until)


@handle
class Wire:
    def __init__(self, link: Cell[Link]) -> None:
        self.__link: Cell[Link] = link

    @property
    def file(self) -> int:
        return self.__link.at().file

    @property
    def limit(self) -> float | None:
        return self.__link.at().limit

    def set_limit(self, limit: float | None) -> None:
        self.__link.at().set_limit(limit)

    def let_go(self) -> int:
        file = self.__link.at().file
        self.__link.at().file = -1
        return file

    def pull(self, into: str, at: int, room: int) -> int:
        until = self.__link.at().until()
        while True:
            count = file_read(self.file, into, at, room)
            if count >= 0:
                return count
            self.__link.at().again(count, False, until)

    def pull_from(self, into: str, room: int, flags: int) -> tuple[int, Place]:
        until = self.__link.at().until()
        limit = self.limit
        if room == 0 and limit is not None and limit > 0.0:
            self.__link.at().waits(False, until)
        while True:
            place = Place("", 0, flags)
            place.host = net_take_from(self.file, into, room, place.parts)
            count = place.at(4)
            if count >= 0:
                return count, place
            self.__link.at().again(count, False, until)

    def push(self, data: str, at: int, size: int, until: float) -> int:
        while True:
            count = net_give(self.file, data, at, size)
            if count >= 0:
                return count
            self.__link.at().again(count, True, until)

    def until(self) -> float:
        return self.__link.at().until()

    def push_to(self, data: str, flags: int, place: Place) -> int:
        raw_put(place.parts, 4, flags)
        until = self.until()
        while True:
            count = net_give_to(self.file, data, place.host, place.parts)
            if count >= 0:
                return count
            self.__link.at().again(count, True, until)

    def reach(self, place: Place) -> int:
        found = net_connect(self.file, place.host, place.parts)
        if found not in (-EINPROGRESS, -EINTR) or self.limit == 0.0:
            return -found
        self.__link.at().waits(True, self.until())
        code: Raw[int] = raw_new(1)
        found = net_told(self.file, 0xFFFF if sys.platform == "darwin" else 1, 4103 if sys.platform == "darwin" else 4, code)
        failed = raw_at(code, 0)
        raw_free(code)
        return -found if found < 0 else failed

    def taken(self) -> int:
        until = self.until()
        while True:
            file = net_accept(self.file)
            if file >= 0:
                return file
            self.__link.at().again(file, False, until)


def wire_over(file: int, limit: float | None) -> Wire:
    return Wire(cell(Link(file, limit)))


