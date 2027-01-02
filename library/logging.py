from collections.abc import Iterator
from typing import Literal, Self

from _logged import (
    BASIC_FORMATS,
    Filter,
    Formatter,
    LogRecord,
    Screen,
    addLevelName,
    check_level,
    error_of,
    getLevelName,
    getLevelNamesMapping,
    lets_through,
    log_record,
)
from _outputs import FileHandler, Handler, NullHandler, StreamHandler, deliver, streamed
from typethon import Raw, borrow, inout, own

__all__ = [
    "BASIC_FORMAT",
    "CRITICAL",
    "DEBUG",
    "ERROR",
    "FATAL",
    "FileHandler",
    "Filter",
    "Formatter",
    "Handler",
    "INFO",
    "LogRecord",
    "Logger",
    "NOTSET",
    "NullHandler",
    "StreamHandler",
    "WARN",
    "WARNING",
    "addLevelName",
    "basicConfig",
    "critical",
    "debug",
    "disable",
    "error",
    "exception",
    "fatal",
    "getLevelName",
    "getLevelNamesMapping",
    "getLogger",
    "info",
    "log",
    "root",
    "shutdown",
    "warning",
]
__lacks__ = {
    "LoggerAdapter": "pass `extra={...}` to each call, or write a function that adds the text",
    "captureWarnings": "write `with warnings.catch_warnings(record=True) as caught:` and log each one",
    "getLogRecordFactory": "add a filter that changes the record",
    "lastResort": "a logger without a handler writes warnings to stderr",
    "makeLogRecord": "call a method of a logger, which makes the record",
    "setLogRecordFactory": "add a filter that changes the record",
    "setLoggerClass": "typethon has one class of loggers",
    "warn": "write `logging.warning(...)`",
}

CRITICAL = 50
FATAL = 50
ERROR = 40
WARNING = 30
WARN = 30
INFO = 20
DEBUG = 10
NOTSET = 0
LEVELS = {
    "CRITICAL": 50,
    "FATAL": 50,
    "ERROR": 40,
    "WARNING": 30,
    "WARN": 30,
    "INFO": 20,
    "DEBUG": 10,
    "NOTSET": 0,
}
BASIC_FORMAT = "%(levelname)s:%(name)s:%(message)s"


def raw_caller() -> Raw[int]: ...


def __contains__(name: str) -> bool:
    return name in LEVELS


def __getattr__(name: str) -> int:
    if name not in LEVELS:
        raise AttributeError(f"module 'logging' has no attribute '{name}'")
    return LEVELS[name]


class Node:
    def __init__(self, name: str, parent: Logger | None, level: int) -> None:
        self.name: str = name
        self.parent: Logger | None = parent
        self.level: int = level
        self.propagate: bool = True
        self.disabled: bool = False
        self.handlers: list[Cell[Handler]] = []
        self.screens: list[Cell[Screen]] = []


class Manager:
    def __init__(self) -> None:
        self.disabled: int = 0
        self.known: dict[str, Logger] = {}


@handle
class Handlers:
    def __init__(self, node: Cell[Node]) -> None:
        self.__node: Cell[Node] = node

    def __len__(self) -> int:
        return len(self.__node.at().handlers)

    def __iter__(self) -> Iterator[Lent[Handler]]:
        for held in self.__node.at().handlers.copy():
            yield held.at()

    def __getitem__(self, at: int) -> borrow[Handler]:
        return self.__node.at().handlers[at].at()

    def __contains__(self, handler: Handler) -> bool:
        return place_of(self.__node.at().handlers, handler) >= 0

    def append(self, handler: own[Handler]) -> None:
        self.__node.at().handlers.append(cell(handler))

    def remove(self, handler: Handler) -> None:
        at = place_of(self.__node.at().handlers, handler)
        if at < 0:
            raise ValueError("list.remove(x): x not in list")
        self.__node.at().handlers.pop(at)

    def clear(self) -> None:
        self.__node.at().handlers.clear()

    def __repr__(self) -> str:
        return "[" + ", ".join([repr(held.at()) for held in self.__node.at().handlers]) + "]"


def place_of(all: list[Cell[Handler]], handler: Handler) -> int:
    for at in range(len(all)):
        if all[at].at() == handler:
            return at
    return -1


@handle
class Logger:
    def __init__(self, name: str, parent: Logger | None, level: int) -> None:
        self.__node: Cell[Node] = cell(Node(name, parent, level))

    @inner
    def node(self) -> borrow[Node]:
        return self.__node.at()

    def __eq__(self, other: Logger) -> bool:
        return self.node().name == other.node().name

    @property
    def name(self) -> str:
        return self.node().name

    @property
    def level(self) -> int:
        return self.node().level

    @property
    def parent(self) -> Logger | None:
        return self.node().parent

    @property
    def propagate(self) -> bool:
        return self.node().propagate

    @propagate.setter
    def propagate(self, value: bool) -> None:
        self.node().propagate = value

    @property
    def disabled(self) -> bool:
        return self.node().disabled

    @disabled.setter
    def disabled(self, value: bool) -> None:
        self.node().disabled = value

    @property
    def handlers(self) -> Handlers:
        return Handlers(self.__node)

    def setLevel(self, level: int | str) -> None:
        self.node().level = check_level(level)

    def getEffectiveLevel(self) -> int:
        level = self.node().level
        above = self.parent
        while level == 0 and above is not None:
            level = above.node().level
            above = above.parent
        return level

    def isEnabledFor(self, level: int) -> bool:
        if self.node().disabled or MANAGER.at().disabled >= level:
            return False
        return level >= self.getEffectiveLevel()

    def getChild(self, suffix: str) -> Logger:
        return getLogger(suffix if self.node().parent is None else f"{self.name}.{suffix}")

    def addHandler(self, hdlr: own[Handler]) -> None:
        if place_of(self.node().handlers, hdlr) < 0:
            self.node().handlers.append(cell(hdlr))

    def removeHandler(self, hdlr: Handler) -> None:
        at = place_of(self.node().handlers, hdlr)
        if at >= 0:
            self.node().handlers.pop(at)

    def hasHandlers(self) -> bool:
        at: Logger | None = self
        while at is not None:
            if len(at.node().handlers) > 0:
                return True
            at = at.parent if at.propagate else None
        return False

    def addFilter(self, filter: own[Screen]) -> None:
        self.node().screens.append(cell(filter))

    def filter(self, record: LogRecord) -> bool:
        return lets_through(self.node().screens, record)

    def handle(self, record: LogRecord) -> None:
        if not self.node().disabled and self.filter(record):
            self.callHandlers(record)

    def callHandlers(self, record: LogRecord) -> None:
        found = False
        at: Logger | None = self
        while at is not None:
            for held in at.node().handlers.copy():
                found = True
                deliver(held, record)
            at = at.parent if at.propagate else None
        if not found and record.levelno >= 30:
            LAST.at().handle(record)

    @rendered
    def debug(
        self,
        msg: own[str],
        template: str | None,
        handled: BaseException | None,
        /,
        *,
        exc_info: bool | BaseException | None = None,
        stack_info: Literal[False] = False,
        stacklevel: Literal[1] = 1,
        extra: own[dict[str, Any] | None] = None,
    ) -> None:
        written(self, 10, (msg, template), raw_caller(), error_of(exc_info, handled), extra)

    def debug__asked(self) -> bool:
        return self.isEnabledFor(10)

    @rendered
    def info(
        self,
        msg: own[str],
        template: str | None,
        handled: BaseException | None,
        /,
        *,
        exc_info: bool | BaseException | None = None,
        stack_info: Literal[False] = False,
        stacklevel: Literal[1] = 1,
        extra: own[dict[str, Any] | None] = None,
    ) -> None:
        written(self, 20, (msg, template), raw_caller(), error_of(exc_info, handled), extra)

    def info__asked(self) -> bool:
        return self.isEnabledFor(20)

    @rendered
    def warning(
        self,
        msg: own[str],
        template: str | None,
        handled: BaseException | None,
        /,
        *,
        exc_info: bool | BaseException | None = None,
        stack_info: Literal[False] = False,
        stacklevel: Literal[1] = 1,
        extra: own[dict[str, Any] | None] = None,
    ) -> None:
        written(self, 30, (msg, template), raw_caller(), error_of(exc_info, handled), extra)

    def warning__asked(self) -> bool:
        return self.isEnabledFor(30)

    @rendered
    def error(
        self,
        msg: own[str],
        template: str | None,
        handled: BaseException | None,
        /,
        *,
        exc_info: bool | BaseException | None = None,
        stack_info: Literal[False] = False,
        stacklevel: Literal[1] = 1,
        extra: own[dict[str, Any] | None] = None,
    ) -> None:
        written(self, 40, (msg, template), raw_caller(), error_of(exc_info, handled), extra)

    def error__asked(self) -> bool:
        return self.isEnabledFor(40)

    @rendered
    def critical(
        self,
        msg: own[str],
        template: str | None,
        handled: BaseException | None,
        /,
        *,
        exc_info: bool | BaseException | None = None,
        stack_info: Literal[False] = False,
        stacklevel: Literal[1] = 1,
        extra: own[dict[str, Any] | None] = None,
    ) -> None:
        written(self, 50, (msg, template), raw_caller(), error_of(exc_info, handled), extra)

    def critical__asked(self) -> bool:
        return self.isEnabledFor(50)

    @rendered
    def exception(
        self,
        msg: own[str],
        template: str | None,
        handled: BaseException | None,
        /,
        *,
        exc_info: bool | BaseException | None = True,
        stack_info: Literal[False] = False,
        stacklevel: Literal[1] = 1,
        extra: own[dict[str, Any] | None] = None,
    ) -> None:
        written(self, 40, (msg, template), raw_caller(), error_of(exc_info, handled), extra)

    def exception__asked(self) -> bool:
        return self.isEnabledFor(40)

    @rendered
    def log(
        self,
        level: int,
        msg: own[str],
        template: str | None,
        handled: BaseException | None,
        /,
        *,
        exc_info: bool | BaseException | None = None,
        stack_info: Literal[False] = False,
        stacklevel: Literal[1] = 1,
        extra: own[dict[str, Any] | None] = None,
    ) -> None:
        if self.isEnabledFor(level):
            written(self, level, (msg, template), raw_caller(), error_of(exc_info, handled), extra)

    def __repr__(self) -> str:
        kind = "RootLogger" if self.node().parent is None else "Logger"
        return f"<{kind} {self.name} ({getLevelName(self.getEffectiveLevel())})>"


def written(
    logger: Logger,
    level: int,
    said: own[tuple[str, str | None]],
    place: Raw[int],
    error: BaseException | None,
    extra: own[dict[str, Any] | None],
) -> None:
    text, template = said
    record = log_record(logger.name, level, text, template, place, error)
    if extra is not None:
        for name in extra:
            if name in TAKEN:
                raise KeyError(f"Attempt to overwrite {name!r} in LogRecord")
        record.facts().more = extra
    logger.handle(record)


TAKEN = ("message", "asctime", "name", "msg", "args", "levelname", "levelno", "pathname", "filename", "module", "lineno", "funcName", "created", "msecs", "relativeCreated", "thread", "threadName", "processName", "process", "exc_info", "exc_text", "stack_info", "taskName")  # fmt: skip
root: Logger = Logger("root", None, 30)
MANAGER: Cell[Manager] = cell(Manager())
LAST: Cell[StreamHandler] = cell(StreamHandler())


def nearest_above(name: str) -> Logger:
    above = name.rpartition(".")[0]
    while above != "":
        if above in MANAGER.at().known:
            return MANAGER.at().known[above]
        above = above.rpartition(".")[0]
    return root


def getLogger(name: str | None = None) -> Logger:
    if name is None or name == "" or name == "root":
        return root
    known = MANAGER.at().known
    if name in known:
        return known[name]
    made = Logger(name, nearest_above(name), 0)
    for other, logger in known.items():
        above = logger.parent
        if other.startswith(f"{name}.") and above is not None and not above.name.startswith(name):
            logger.node().parent = made
    MANAGER.at().known[name] = made
    return made


def prepared() -> Logger:
    if len(root.node().handlers) == 0:
        basicConfig()
    return root


@rendered
def debug(
    msg: own[str],
    template: str | None,
    handled: BaseException | None,
    /,
    *,
    exc_info: bool | BaseException | None = None,
    stack_info: Literal[False] = False,
    stacklevel: Literal[1] = 1,
    extra: own[dict[str, Any] | None] = None,
) -> None:
    written(prepared(), 10, (msg, template), raw_caller(), error_of(exc_info, handled), extra)


def debug__asked() -> bool:
    return prepared().isEnabledFor(10)


@rendered
def info(
    msg: own[str],
    template: str | None,
    handled: BaseException | None,
    /,
    *,
    exc_info: bool | BaseException | None = None,
    stack_info: Literal[False] = False,
    stacklevel: Literal[1] = 1,
    extra: own[dict[str, Any] | None] = None,
) -> None:
    written(prepared(), 20, (msg, template), raw_caller(), error_of(exc_info, handled), extra)


def info__asked() -> bool:
    return prepared().isEnabledFor(20)


@rendered
def warning(
    msg: own[str],
    template: str | None,
    handled: BaseException | None,
    /,
    *,
    exc_info: bool | BaseException | None = None,
    stack_info: Literal[False] = False,
    stacklevel: Literal[1] = 1,
    extra: own[dict[str, Any] | None] = None,
) -> None:
    written(prepared(), 30, (msg, template), raw_caller(), error_of(exc_info, handled), extra)


def warning__asked() -> bool:
    return prepared().isEnabledFor(30)


@rendered
def error(
    msg: own[str],
    template: str | None,
    handled: BaseException | None,
    /,
    *,
    exc_info: bool | BaseException | None = None,
    stack_info: Literal[False] = False,
    stacklevel: Literal[1] = 1,
    extra: own[dict[str, Any] | None] = None,
) -> None:
    written(prepared(), 40, (msg, template), raw_caller(), error_of(exc_info, handled), extra)


def error__asked() -> bool:
    return prepared().isEnabledFor(40)


@rendered
def critical(
    msg: own[str],
    template: str | None,
    handled: BaseException | None,
    /,
    *,
    exc_info: bool | BaseException | None = None,
    stack_info: Literal[False] = False,
    stacklevel: Literal[1] = 1,
    extra: own[dict[str, Any] | None] = None,
) -> None:
    written(prepared(), 50, (msg, template), raw_caller(), error_of(exc_info, handled), extra)


def critical__asked() -> bool:
    return prepared().isEnabledFor(50)


@rendered
def exception(
    msg: own[str],
    template: str | None,
    handled: BaseException | None,
    /,
    *,
    exc_info: bool | BaseException | None = True,
    stack_info: Literal[False] = False,
    stacklevel: Literal[1] = 1,
    extra: own[dict[str, Any] | None] = None,
) -> None:
    written(prepared(), 40, (msg, template), raw_caller(), error_of(exc_info, handled), extra)


def exception__asked() -> bool:
    return prepared().isEnabledFor(40)


@rendered
def fatal(
    msg: own[str],
    template: str | None,
    handled: BaseException | None,
    /,
    *,
    exc_info: bool | BaseException | None = None,
    stack_info: Literal[False] = False,
    stacklevel: Literal[1] = 1,
    extra: own[dict[str, Any] | None] = None,
) -> None:
    written(prepared(), 50, (msg, template), raw_caller(), error_of(exc_info, handled), extra)


def fatal__asked() -> bool:
    return prepared().isEnabledFor(50)


@rendered
def log(
    level: int,
    msg: own[str],
    template: str | None,
    handled: BaseException | None,
    /,
    *,
    exc_info: bool | BaseException | None = None,
    stack_info: Literal[False] = False,
    stacklevel: Literal[1] = 1,
    extra: own[dict[str, Any] | None] = None,
) -> None:
    logger = prepared()
    if logger.isEnabledFor(level):
        written(logger, level, (msg, template), raw_caller(), error_of(exc_info, handled), extra)


def configured(
    chosen: own[list[Handler]], format: str | None, datefmt: str | None, style: str, level: int | str | None
) -> None:
    if style not in BASIC_FORMATS:
        raise ValueError("Style must be one of: %,{,$")
    shape = BASIC_FORMATS[style] if format is None else format
    for handler in chosen:
        if handler.formatter is None:
            handler.setFormatter(Formatter(shape, datefmt, style))
        root.addHandler(handler)
    if level is not None:
        root.setLevel(level)


def has_any(force: bool) -> bool:
    if force:
        for held in root.node().handlers.copy():
            held.at().close()
        root.node().handlers.clear()
    return len(root.node().handlers) > 0


def basicConfig(
    *,
    filename: AnyPath | None = None,
    filemode: str = "a",
    format: str | None = None,
    datefmt: str | None = None,
    style: str = "%",
    level: int | str | None = None,
    force: bool = False,
    encoding: str | None = None,
    errors: str | None = "backslashreplace",
) -> None:
    if has_any(force):
        return
    chosen: list[Handler] = []
    if filename is None:
        chosen.append(StreamHandler())
    else:
        chosen.append(FileHandler(filename, filemode, encoding, False, errors))
    configured(chosen, format, datefmt, style, level)


def basicConfig__stream[T: TextIO](
    *,
    stream: inout[T],
    format: str | None = None,
    datefmt: str | None = None,
    style: str = "%",
    level: int | str | None = None,
    force: bool = False,
) -> None:
    if not has_any(force):
        chosen: list[Handler] = []
        chosen.append(streamed(stream))
        configured(chosen, format, datefmt, style, level)


def basicConfig__handlers(
    *,
    handlers: own[list[Handler]],
    format: str | None = None,
    datefmt: str | None = None,
    style: str = "%",
    level: int | str | None = None,
    force: bool = False,
) -> None:
    if not has_any(force):
        configured(handlers, format, datefmt, style, level)


def disable(level: int | str = 50) -> None:
    MANAGER.at().disabled = check_level(level)


def shutdown() -> None:
    has_any(True)
