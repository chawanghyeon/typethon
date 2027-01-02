import os
import time
from collections.abc import Callable

from traceback import text_of
from typethon import Raw, borrow, own

__all__ = [
    "BASIC_FORMATS",
    "Filter",
    "Formatter",
    "LogRecord",
    "Screen",
    "addLevelName",
    "check_level",
    "error_of",
    "getLevelName",
    "getLevelNamesMapping",
    "log_record",
    "lets_through",
]

START = time.time_ns()
BASIC_FORMATS = {
    "%": "%(levelname)s:%(name)s:%(message)s",
    "{": "{levelname}:{name}:{message}",
    "$": "${levelname}:${name}:${message}",
}
PERCENT_KINDS = "diouxXeEfFgGcrsa%"
FIELDS = (
    "name", "msg", "message", "asctime", "levelname", "levelno", "pathname", "filename", "module", "lineno", "funcName",
    "created", "msecs", "relativeCreated", "thread", "threadName", "processName", "process", "exc_text", "stack_info",
)  # fmt: skip

Shown = str | int | float | None


class Levels:
    def __init__(self) -> None:
        self.names: dict[int, str] = {
            50: "CRITICAL",
            40: "ERROR",
            30: "WARNING",
            20: "INFO",
            10: "DEBUG",
            0: "NOTSET",
        }
        self.numbers: dict[str, int] = {
            "CRITICAL": 50,
            "FATAL": 50,
            "ERROR": 40,
            "WARN": 30,
            "WARNING": 30,
            "INFO": 20,
            "DEBUG": 10,
            "NOTSET": 0,
        }


LEVELS: Cell[Levels] = cell(Levels())


def place_file(at: Raw[int]) -> str: ...


def place_line(at: Raw[int]) -> int: ...


def place_func(at: Raw[int]) -> str: ...


def thread_number() -> int: ...


def getLevelNamesMapping() -> dict[str, int]:
    return LEVELS.at().numbers.copy()


def getLevelName(level: int) -> str:
    return LEVELS.at().names.get(level, f"Level {level}")


def addLevelName(level: int, levelName: str) -> None:
    levels = LEVELS.at()
    levels.names[level] = levelName
    levels.numbers[levelName] = level


def check_level(level: int | str) -> int:
    if isinstance(level, int):
        return level
    numbers = LEVELS.at().numbers
    if level not in numbers:
        raise ValueError(f"Unknown level: {level!r}")
    return numbers[level]


class Facts:
    def __init__(self, name: str, levelno: int, text: own[str], template: str | None, place: Raw[int]) -> None:
        self.name: str = name
        self.levelno: int = levelno
        self.levelname: str = getLevelName(levelno)
        self.msg: str = text if template is None else template
        self.text: str = text
        self.place: Raw[int] = place
        self.nanoseconds: int = time.time_ns()
        self.error: BaseException | None = None
        self.message: str | None = None
        self.asctime: str | None = None
        self.exc_text: str | None = None
        self.more: dict[str, Any] = {}


@handle
class LogRecord:
    def __init__(self, facts: own[Facts]) -> None:
        self.__facts: Cell[Facts] = cell(facts)

    @inner
    def facts(self) -> borrow[Facts]:
        return self.__facts.at()

    @property
    def name(self) -> str:
        return self.facts().name

    @name.setter
    def name(self, value: str) -> None:
        self.facts().name = value

    @property
    def msg(self) -> str:
        return self.facts().msg

    @msg.setter
    def msg(self, value: str) -> None:
        self.facts().msg = value
        self.facts().text = value

    @property
    def levelno(self) -> int:
        return self.facts().levelno

    @levelno.setter
    def levelno(self, value: int) -> None:
        self.facts().levelno = value

    @property
    def levelname(self) -> str:
        return self.facts().levelname

    @levelname.setter
    def levelname(self, value: str) -> None:
        self.facts().levelname = value

    @property
    def message(self) -> str:
        made = self.facts().message
        if made is None:
            raise AttributeError("'LogRecord' object has no attribute 'message'")
        return made

    @message.setter
    def message(self, value: str) -> None:
        self.facts().message = value

    @property
    def asctime(self) -> str:
        made = self.facts().asctime
        if made is None:
            raise AttributeError("'LogRecord' object has no attribute 'asctime'")
        return made

    @asctime.setter
    def asctime(self, value: str) -> None:
        self.facts().asctime = value

    @property
    def pathname(self) -> str:
        return os.path.abspath(place_file(self.facts().place))

    @property
    def filename(self) -> str:
        return os.path.basename(place_file(self.facts().place))

    @property
    def module(self) -> str:
        return os.path.splitext(self.filename)[0]

    @property
    def lineno(self) -> int:
        return place_line(self.facts().place)

    @property
    def funcName(self) -> str:
        return place_func(self.facts().place)

    @property
    def created(self) -> float:
        return self.facts().nanoseconds / 1e9

    @property
    def msecs(self) -> float:
        return float(self.facts().nanoseconds % 1000000000 // 1000000)

    @property
    def relativeCreated(self) -> float:
        return (self.facts().nanoseconds - START) / 1e6

    @property
    def thread(self) -> int:
        return thread_number()

    @property
    def threadName(self) -> str:
        return "MainThread"

    @property
    def process(self) -> int:
        return os.getpid()

    @property
    def processName(self) -> str:
        return "MainProcess"

    @property
    def exc_info(self) -> BaseException | None:
        return self.facts().error

    @property
    def exc_text(self) -> str | None:
        return self.facts().exc_text

    @exc_text.setter
    def exc_text(self, value: str | None) -> None:
        self.facts().exc_text = value

    @property
    def stack_info(self) -> str | None:
        return None

    def getMessage(self) -> str:
        return self.facts().text

    def __getattr__(self, name: str) -> borrow[Any]:
        more = self.facts().more
        if name not in more:
            raise AttributeError(f"'LogRecord' object has no attribute '{name}'")
        return more[name]

    def __setattr__(self, name: str, value: Given) -> None:
        self.facts().more[name] = value.held

    def __repr__(self) -> str:
        line = f"{place_file(self.facts().place)}, {self.lineno}"
        return f'<LogRecord: {self.name}, {self.levelno}, {line}, "{self.msg}">'


def log_record(
    name: str, level: int, text: own[str], template: str | None, place: Raw[int], error: BaseException | None
) -> LogRecord:
    facts = Facts(name, level, text, template, place)
    facts.error = error
    return LogRecord(facts)


def error_of(exc_info: bool | BaseException | None, handled: BaseException | None) -> BaseException | None:
    if isinstance(exc_info, BaseException):
        return exc_info
    if exc_info is None or not exc_info:
        return None
    if handled is None:
        raise NotImplementedError("`exc_info=True` names the exception of the `except` block around the call: pass the exception itself, as `exc_info=e`")
    return handled


class Filter:
    def __init__(self, name: str = "") -> None:
        self.name: str = name

    def filter(self, record: LogRecord) -> bool:
        name = self.name
        return name == "" or record.name == name or record.name.startswith(f"{name}.")


Screen = Filter | Callable[[LogRecord], bool]


def lets_through(screens: list[Cell[Screen]], record: LogRecord) -> bool:
    for at in range(len(screens)):
        held = screens[at]
        screen = held.at()
        passes = screen.filter(record) if isinstance(screen, Filter) else screen(record)
        if not passes:
            return False
    return True


class Part:
    def __init__(self, text: str, field: str, spec: str) -> None:
        self.text: str = text
        self.field: str = field
        self.spec: str = spec


def shown_of(record: LogRecord, field: str) -> Shown:
    match field:
        case "message":
            return record.message
        case "asctime":
            return record.asctime
        case "levelname":
            return record.levelname
        case "name":
            return record.name
        case "msg":
            return record.msg
        case "levelno":
            return record.levelno
        case "lineno":
            return record.lineno
        case "funcName":
            return record.funcName
        case _:
            return rare_of(record, field)


def rare_of(record: LogRecord, field: str) -> Shown:
    match field:
        case "pathname":
            return record.pathname
        case "filename":
            return record.filename
        case "module":
            return record.module
        case "created":
            return record.created
        case "msecs":
            return record.msecs
        case "relativeCreated":
            return record.relativeCreated
        case "thread":
            return record.thread
        case "threadName":
            return record.threadName
        case "process":
            return record.process
        case "processName":
            return record.processName
        case "exc_text":
            return record.exc_text
        case _:
            return None


def percent_end(fmt: str, at: int) -> int:
    end = at
    while end < len(fmt) and fmt[end] in "#0+ -":
        end += 1
    while end < len(fmt) and (fmt[end] in "*." or fmt[end].isdecimal()):
        end += 1
    return end + 1 if end < len(fmt) and fmt[end] in PERCENT_KINDS else -1


def percent_parts(fmt: str) -> list[Part]:
    parts: list[Part] = []
    at = 0
    start = fmt.find("%")
    while start >= 0:
        if fmt[start + 1 : start + 2] == "%":
            parts.append(Part(fmt[at : start + 1], "", ""))
            at = start + 2
            start = fmt.find("%", at)
            continue
        close = fmt.find(")", start)
        end = percent_end(fmt, close + 1) if fmt[start + 1 : start + 2] == "(" and close > 0 else -1
        if end < 0:
            raise ValueError(f"Invalid format '{fmt}' for '%' style")
        parts.append(Part(fmt[at:start], fmt[start + 2 : close], f"%{fmt[close + 1 : end]}"))
        at = end
        start = fmt.find("%", at)
    parts.append(Part(fmt[at:], "", ""))
    return parts


def brace_field(text: str) -> tuple[str, str]:
    at = 0
    while at < len(text) and text[at] not in "!:":
        at += 1
    name = text[:at]
    if text[at : at + 1] == "!" and text[at + 1 : at + 2] not in ("r", "s", "a"):
        raise ValueError(f"invalid format: invalid conversion: {text[at + 1 : at + 2]!r}")
    if name == "" or not name.replace(".", "_").replace("[", "_").replace("]", "_").isidentifier():
        raise ValueError(f"invalid format: invalid field name/expression: {name!r}")
    return name, "{" + text[at:] + "}"


def brace_parts(fmt: str) -> list[Part]:
    parts: list[Part] = []
    text = ""
    at = 0
    while at < len(fmt):
        c = fmt[at]
        if c in "{}" and fmt[at + 1 : at + 2] == c:
            text += c
            at += 2
        elif c == "}":
            raise ValueError("invalid format: Single '}' encountered in format string")
        elif c == "{":
            close = fmt.find("}", at)
            if close < 0:
                raise ValueError("invalid format: expected '}' before end of string")
            name, spec = brace_field(fmt[at + 1 : close])
            parts.append(Part(text, name, spec))
            text = ""
            at = close + 1
        else:
            text += c
            at += 1
    parts.append(Part(text, "", ""))
    return parts


def dollar_parts(fmt: str) -> list[Part]:
    parts: list[Part] = []
    at = 0
    start = fmt.find("$")
    while start >= 0:
        if fmt[start + 1 : start + 2] == "$":
            parts.append(Part(fmt[at : start + 1], "", ""))
            at = start + 2
            start = fmt.find("$", at)
            continue
        is_braced = fmt[start + 1 : start + 2] == "{"
        first = start + 2 if is_braced else start + 1
        end = first
        while end < len(fmt) and fmt[end].isascii() and (fmt[end] == "_" or fmt[end].isalnum()):
            end += 1
        if end == first or fmt[first].isdecimal() or (is_braced and fmt[end : end + 1] != "}"):
            raise ValueError("invalid format: bare '$' not allowed")
        parts.append(Part(fmt[at:start], fmt[first:end], "%s"))
        at = end + 1 if is_braced else end
        start = fmt.find("$", at)
    parts.append(Part(fmt[at:], "", ""))
    return parts


def parts_of(fmt: str, style: str) -> list[Part]:
    if style == "%":
        return percent_parts(fmt)
    return brace_parts(fmt) if style == "{" else dollar_parts(fmt)


class Formatter:
    datefmt: str | None

    def __init__(
        self,
        fmt: str | None = None,
        datefmt: str | None = None,
        style: str = "%",
        validate: bool = True,
        *,
        defaults: own[dict[str, Any] | None] = None,
    ) -> None:
        if style not in BASIC_FORMATS:
            raise ValueError("Style must be one of: %,{,$")
        text = fmt if fmt is not None and fmt != "" else "%(message)s" if style == "%" else "{message}" if style == "{" else "${message}"
        self.__style: str = style
        self.__parts: list[Part] = parts_of(text, style)
        self.__defaults: dict[str, Any] = {} if defaults is None else defaults
        self.datefmt = datefmt
        if validate and not any([part.field != "" for part in self.__parts]):
            raise ValueError(f"Invalid format '{text}' for '%' style" if style == "%" else "invalid format: no fields")

    def usesTime(self) -> bool:
        return any([part.field == "asctime" for part in self.__parts])

    def formatTime(self, record: LogRecord, datefmt: str | None = None) -> str:
        when = time.localtime(record.created)
        if datefmt is not None and datefmt != "":
            return time.strftime(datefmt, when)
        return f"{time.strftime('%Y-%m-%d %H:%M:%S', when)},{int(record.msecs):03d}"

    def formatException(self, ei: BaseException) -> str:
        return text_of(ei, True).removesuffix("\n")

    def __filled(self, part: Part, record: LogRecord) -> str:
        field = part.field
        is_brace = self.__style == "{"
        if field in FIELDS:
            shown = shown_of(record, field)
            if part.spec in ("%s", "{}"):
                return str(shown)
            return part.spec.format(shown) if is_brace else part.spec % (shown,)
        more = record.facts().more
        if field not in more and field not in self.__defaults:
            if field == "taskName":
                raise NotImplementedError("typethon keeps no name of the running task in a log record")
            raise ValueError(f"Formatting field not found in record: {field!r}")
        other = more[field] if field in more else self.__defaults[field]
        return part.spec.format(other) if is_brace else part.spec % (other,)

    def formatMessage(self, record: LogRecord) -> str:
        made = ""
        for part in self.__parts:
            made += part.text
            if part.field != "":
                made += self.__filled(part, record)
        return made

    def format(self, record: LogRecord) -> str:
        record.message = record.getMessage()
        if self.usesTime():
            record.asctime = self.formatTime(record, self.datefmt)
        whole = self.formatMessage(record)
        error = record.exc_info
        if error is not None and record.exc_text is None:
            record.exc_text = self.formatException(error)
        said = record.exc_text
        if said is None or said == "":
            return whole
        return whole + said if whole.endswith("\n") else f"{whole}\n{said}"
