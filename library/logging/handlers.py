import os
import re
import time
from collections.abc import Callable
from datetime import time as Clock
from typing import Self

from _logged import LogRecord
from _outputs import FileHandler, failed
from typethon import borrow, inout, own

__all__ = ["BaseRotatingHandler", "RotatingFileHandler", "TimedRotatingFileHandler"]
__lacks__ = {
    "BufferingHandler": "write a class that extends `logging.Handler` and keeps the texts in a list",
    "HTTPHandler": "write a class that extends `logging.Handler` and sends the text in its `emit`",
    "MemoryHandler": "write a class that extends `logging.Handler` and keeps the texts in a list",
    "QueueHandler": "typethon runs one thread, so give the logger the handler itself",
    "QueueListener": "typethon runs one thread, so give the logger the handler itself",
    "SMTPHandler": "write a class that extends `logging.Handler` and sends the mail in its `emit`",
    "SysLogHandler": "write to stderr, which the service manager passes on to the system log",
    "WatchedFileHandler": "write `RotatingFileHandler`, or open the file again after it was moved",
}

MIDNIGHT = 86400
UNITS = {"S": 1, "M": 60, "H": 3600, "D": MIDNIGHT, "MIDNIGHT": MIDNIGHT}
SHAPES = {"S": "%Y-%m-%d_%H-%M-%S", "M": "%Y-%m-%d_%H-%M", "H": "%Y-%m-%d_%H"}
ENDS = {"S": r"\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d", "M": r"\d{4}-\d\d-\d\d_\d\d-\d\d", "H": r"\d{4}-\d\d-\d\d_\d\d"}


@handle
class BaseRotatingHandler(FileHandler):
    def shouldRollover(self: inout[Self], record: LogRecord) -> bool:
        return False

    def doRollover(self: inout[Self]) -> None:
        return

    def rotation_filename(self, default_name: str) -> str:
        return default_name

    def rotate(self, source: str, dest: str) -> None:
        if os.path.exists(source):
            os.rename(source, dest)

    def emit(self: inout[Self], record: LogRecord) -> None:
        try:
            if self.shouldRollover(record):
                self.doRollover()
        except RecursionError:
            raise
        except Exception as e:
            failed(self, record, e)
            return
        super().emit(record)

    def may_move(self) -> bool:
        path = self.target().path
        return os.path.isfile(path) or not os.path.exists(path)


@handle
class RotatingFileHandler(BaseRotatingHandler):
    maxBytes: int
    backupCount: int

    def __init__(
        self,
        filename: AnyPath,
        mode: str = "a",
        maxBytes: int = 0,
        backupCount: int = 0,
        encoding: str | None = None,
        delay: bool = False,
        errors: str | None = None,
    ) -> None:
        super().__init__(filename, "a" if maxBytes > 0 else mode, encoding, delay, errors)
        self.maxBytes = maxBytes
        self.backupCount = backupCount

    def shouldRollover(self: inout[Self], record: LogRecord) -> bool:
        if self.target().file is None:
            self.target().begin()
        if self.maxBytes <= 0:
            return False
        place = self.target().tell()
        return place > 0 and place + len(self.format(record)) + 1 >= self.maxBytes and self.may_move()

    def doRollover(self: inout[Self]) -> None:
        self.target().end()
        base = self.target().path
        for at in range(self.backupCount - 1, 0, -1):
            source = self.rotation_filename(f"{base}.{at}")
            if os.path.exists(source):
                os.replace(source, self.rotation_filename(f"{base}.{at + 1}"))
        if self.backupCount > 0:
            dest = self.rotation_filename(f"{base}.1")
            if os.path.exists(dest):
                os.remove(dest)
            self.rotate(base, dest)
        if not self.target().delay:
            self.target().begin()


class Times:
    def __init__(self, when: str, interval: int, utc: bool, at_time: Clock | None) -> None:
        self.when: str = when
        self.interval: int = interval
        self.utc: bool = utc
        self.at: int = MIDNIGHT if at_time is None else (at_time.hour * 60 + at_time.minute) * 60 + at_time.second
        self.next: int = 0

    def moment(self, seconds: int) -> time.struct_time:
        return time.gmtime(seconds) if self.utc else time.localtime(seconds)

    def after(self, now: int) -> int:
        weekly = self.when.startswith("W")
        if self.when != "MIDNIGHT" and not weekly:
            return now + self.interval
        t = self.moment(now)
        left = self.at - ((t.tm_hour * 60 + t.tm_min) * 60 + t.tm_sec)
        day = t.tm_wday
        if left <= 0:
            left += MIDNIGHT
            day = (day + 1) % 7
        result = now + left + self.interval - (MIDNIGHT * 7 if weekly else MIDNIGHT)
        if weekly:
            result += (int(self.when[1]) - day) % 7 * MIDNIGHT
        if self.utc or t.tm_isdst == self.moment(result).tm_isdst:
            return result
        if t.tm_isdst > 0:
            return result + 3600
        return result - 3600 if self.moment(result - 3600).tm_isdst > 0 else result

    def start(self, now: int) -> time.struct_time:
        since = self.next - self.interval
        t = self.moment(since)
        is_summer = self.moment(now).tm_isdst
        if self.utc or t.tm_isdst == is_summer:
            return t
        return self.moment(since + (3600 if is_summer > 0 else -3600))


def checked_when(when: str) -> str:
    made = when.upper()
    if made.startswith("W"):
        if len(made) != 2:
            raise ValueError(f"You must specify a day for weekly rollover from 0 to 6 (0 is Monday): {made}")
        if made[1] not in "0123456":
            raise ValueError(f"Invalid day specified for weekly rollover: {made}")
    elif made not in UNITS:
        raise ValueError(f"Invalid rollover interval specified: {made}")
    return made


@handle
class TimedRotatingFileHandler(BaseRotatingHandler):
    backupCount: int
    suffix: str

    def __init__(
        self,
        filename: AnyPath,
        when: str = "h",
        interval: int = 1,
        backupCount: int = 0,
        encoding: str | None = None,
        delay: bool = False,
        utc: bool = False,
        atTime: Clock | None = None,
        errors: str | None = None,
    ) -> None:
        super().__init__(filename, "a", encoding, delay, errors)
        unit = checked_when(when)
        times = Times(unit, UNITS.get(unit, MIDNIGHT * 7) * interval, utc, atTime)
        path = self.target().path
        times.next = times.after(int(os.stat(path).st_mtime) if os.path.exists(path) else int(time.time()))
        self.__times: Cell[Times] = cell(times)
        self.suffix = SHAPES.get(unit, "%Y-%m-%d")
        self.backupCount = backupCount

    @property
    def rolloverAt(self) -> int:
        return self.__times.at().next

    @rolloverAt.setter
    def rolloverAt(self, value: int) -> None:
        self.__times.at().next = value

    @property
    def when(self) -> str:
        return self.__times.at().when

    @property
    def interval(self) -> int:
        return self.__times.at().interval

    def computeRollover(self, currentTime: int) -> int:
        return self.__times.at().after(currentTime)

    def shouldRollover(self: inout[Self], record: LogRecord) -> bool:
        now = int(time.time())
        times = self.__times.at()
        if now < times.next:
            return False
        if self.may_move():
            return True
        times.next = times.after(now)
        return False

    def getFilesToDelete(self) -> list[str]:
        folder, base = os.path.split(self.target().path)
        end = re.compile(ENDS.get(self.when, r"\d{4}-\d\d-\d\d"), re.ASCII)
        found = [
            os.path.join(folder, name)
            for name in os.listdir(folder)
            if name.startswith(f"{base}.") and end.fullmatch(name[len(base) + 1 :]) is not None
        ]
        found.sort()
        return found[: max(len(found) - self.backupCount, 0)]

    def doRollover(self: inout[Self]) -> None:
        now = int(time.time())
        times = self.__times.at()
        base = self.target().path
        dest = self.rotation_filename(f"{base}.{time.strftime(self.suffix, times.start(now))}")
        if os.path.exists(dest):
            return
        self.target().end()
        self.rotate(base, dest)
        if self.backupCount > 0:
            for old in self.getFilesToDelete():
                os.remove(old)
        if not self.target().delay:
            self.target().begin()
        times.next = times.after(now)
