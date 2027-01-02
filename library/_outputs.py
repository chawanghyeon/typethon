import os
import sys
from typing import Self

from _logged import Formatter, LogRecord, Screen, check_level, getLevelName, lets_through
from traceback import text_of
from typethon import borrow, inout, own

__all__ = ["FileHandler", "Handler", "NullHandler", "StreamHandler", "deliver", "failed", "opened_log", "streamed"]

numbers: Cell[list[int]] = cell([0])


class State:
    def __init__(self, level: int) -> None:
        self.level: int = level
        self.name: str | None = None
        self.formatter: Formatter | None = None
        self.screens: list[Cell[Screen]] = []
        self.is_busy: bool = False
        self.is_closed: bool = False


PLAIN: Cell[Formatter] = cell(Formatter())


def next_number() -> int:
    numbers.at()[0] += 1
    return numbers.at()[0]


@handle
class Handler:
    def __init__(self, level: int | str = 0) -> None:
        self.__number: int = next_number()
        self.__state: Cell[State] = cell(State(check_level(level)))

    @inner
    def state(self) -> borrow[State]:
        return self.__state.at()

    def __eq__(self, other: Handler) -> bool:
        return self.__number == other.__number

    @property
    def level(self) -> int:
        return self.state().level

    @property
    def name(self) -> str | None:
        return self.state().name

    @name.setter
    def name(self, value: str | None) -> None:
        self.state().name = value

    def get_name(self) -> str | None:
        return self.state().name

    def set_name(self, name: str | None) -> None:
        self.state().name = name

    @property
    def formatter(self) -> borrow[Formatter | None]:
        return self.state().formatter

    def setLevel(self, level: int | str) -> None:
        self.state().level = check_level(level)

    def setFormatter(self, fmt: own[Formatter | None]) -> None:
        self.state().formatter = fmt

    def addFilter(self, filter: own[Screen]) -> None:
        self.state().screens.append(cell(filter))

    def filter(self, record: LogRecord) -> bool:
        return lets_through(self.state().screens, record)

    def format(self, record: LogRecord) -> str:
        formatter = self.state().formatter
        if formatter is None:
            return PLAIN.at().format(record)
        return formatter.format(record)

    def emit(self: inout[Self], record: LogRecord) -> None:
        raise NotImplementedError("emit must be implemented by Handler subclasses")

    def handle(self: inout[Self], record: LogRecord) -> bool:
        if not self.filter(record):
            return False
        self.emit(record)
        return True

    def acquire(self) -> None:
        return

    def release(self) -> None:
        return

    def flush(self: inout[Self]) -> None:
        return

    def close(self: inout[Self]) -> None:
        self.state().is_closed = True

    def handleError(self, record: LogRecord) -> None:
        sys.stderr.write(f"--- Logging error ---\nLogged from file {record.filename}, line {record.lineno}\nMessage: {record.msg!r}\n")

    def __repr__(self) -> str:
        return f"<{type(self).__name__} ({getLevelName(self.level)})>"


def failed(handler: Handler, record: LogRecord, error: BaseException) -> None:
    sys.stderr.write(f"--- Logging error ---\n{text_of(error, True)}")
    sys.stderr.write(f"Logged from file {record.filename}, line {record.lineno}\nMessage: {record.msg!r}\n")


def deliver(held: Cell[Handler], record: LogRecord) -> None:
    handler = held.at()
    state = handler.state()
    if record.levelno < state.level:
        return
    if state.is_busy:
        raise RuntimeError("a handler is given a record while it writes another one")
    state.is_busy = True
    try:
        handler.handle(record)
    finally:
        held.at().state().is_busy = False


@handle
class NullHandler(Handler):
    def handle(self: inout[Self], record: LogRecord) -> bool:
        return True

    def emit(self: inout[Self], record: LogRecord) -> None:
        return


class Outlet:
    def __init__(self, sink: int) -> None:
        self.sink: int = sink
        sink_hold(sink, 1)

    def put(self, text: str) -> None:
        stream = 2 if self.sink == -2 else 1
        stream_write(stream, self.sink, text)
        if sink_missed(self.sink):
            raise ValueError("I/O operation on closed file")

    def __del__(self: inout[Self]) -> None:
        sink_hold(self.sink, -1)


@handle
class StreamHandler(Handler):
    terminator: str

    def __init__(self, sink: int = -2) -> None:
        super().__init__()
        self.__outlet: Cell[Outlet] = cell(Outlet(sink))
        self.terminator = "\n"

    def emit(self: inout[Self], record: LogRecord) -> None:
        try:
            self.__outlet.at().put(self.format(record) + self.terminator)
        except RecursionError:
            raise
        except Exception as e:
            failed(self, record, e)

    def __repr__(self) -> str:
        sink = self.__outlet.at().sink
        name = "<stderr> " if sink == -2 else "<stdout> " if sink == -1 else ""
        return f"<{type(self).__name__} {name}({getLevelName(self.level)})>"


def streamed[T: TextIO](stream: inout[T]) -> StreamHandler:
    return StreamHandler(sink=stream.sunk())


def StreamHandler__0() -> StreamHandler:
    return StreamHandler(sink=-2)


def StreamHandler__1[T: TextIO](stream: inout[T]) -> StreamHandler:
    return StreamHandler(sink=stream.sunk())


def StreamHandler__stream[T: TextIO](*, stream: inout[T]) -> StreamHandler:
    return StreamHandler(sink=stream.sunk())


def opened_log(path: str, mode: str, encoding: str | None, errors: str | None) -> TextIO:
    if "b" in mode:
        raise NotImplementedError("a log file holds text; open it without `b`")
    return text_of_file(OpenFile(path, mode, -1, True), mode, -1, encoding, errors, None)


class Target:
    def __init__(self, path: str, mode: str, encoding: str | None, errors: str | None, delay: bool) -> None:
        self.path: str = path
        self.mode: str = mode
        self.encoding: str | None = encoding
        self.errors: str | None = errors
        self.delay: bool = delay
        self.file: TextIO | None = None

    def begin(self: inout[Self]) -> None:
        self.file = opened_log(self.path, self.mode, self.encoding, self.errors)

    def put(self: inout[Self], text: str) -> None:
        file = self.file
        if file is not None:
            file.write(text)
            file.flush()

    def tell(self: inout[Self]) -> int:
        file = self.file
        return 0 if file is None else file.tell()

    def end(self: inout[Self]) -> None:
        file = self.file
        if file is not None:
            file.close()
        self.file = None


@handle
class FileHandler(Handler):
    terminator: str

    def __init__(
        self,
        filename: AnyPath,
        mode: str = "a",
        encoding: str | None = None,
        delay: bool = False,
        errors: str | None = None,
    ) -> None:
        super().__init__()
        target = Target(os.path.abspath(fspath(filename)), mode, encoding, errors, delay)
        if not delay:
            target.begin()
        self.__target: Cell[Target] = cell(target)
        self.terminator = "\n"

    @inner
    def target(self) -> borrow[Target]:
        return self.__target.at()

    @property
    def baseFilename(self) -> str:
        return self.target().path

    @property
    def mode(self) -> str:
        return self.target().mode

    @property
    def encoding(self) -> str | None:
        return self.target().encoding

    @property
    def delay(self) -> bool:
        return self.target().delay

    def emit(self: inout[Self], record: LogRecord) -> None:
        try:
            target = self.target()
            if target.file is None:
                if target.mode == "w" and self.state().is_closed:
                    return
                target.begin()
            line = self.format(record) + self.terminator
            self.target().put(line)
        except RecursionError:
            raise
        except Exception as e:
            failed(self, record, e)

    def flush(self: inout[Self]) -> None:
        file = self.target().file
        if file is not None:
            file.flush()

    def close(self: inout[Self]) -> None:
        self.target().end()
        super().close()

    def __repr__(self) -> str:
        return f"<{type(self).__name__} {self.baseFilename} ({getLevelName(self.level)})>"
