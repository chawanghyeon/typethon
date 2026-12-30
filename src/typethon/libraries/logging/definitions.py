from __future__ import annotations

import copy
import os
import time
from typing import Final, NoReturn, Self

from typethon import borrow, inout, own

CRITICAL: Final = 50
FATAL: Final = 50
ERROR: Final = 40
WARNING: Final = 30
WARN: Final = 30
INFO: Final = 20
DEBUG: Final = 10
NOTSET: Final = 0
BASIC_FORMAT: Final = "%(levelname)s:%(name)s:%(message)s"
STAMP: Final = "%Y-%m-%d %H:%M:%S"
KEEPS_EMPTY: Final = 1
OTHER_ATTRIBUTES: Final = "Logger info"
TEXT_FIELDS: Final = ("message", "asctime", "levelname", "name", "processName", "threadName")
INT_FIELDS: Final = ("levelno", "process")
FLOAT_FIELDS: Final = ("created", "msecs")
LEVEL_NAMES: dict[int, str] = {
    50: "CRITICAL",
    40: "ERROR",
    30: "WARNING",
    20: "INFO",
    10: "DEBUG",
    0: "NOTSET",
}
LEVEL_ATTRIBUTES: dict[str, int] = {
    "CRITICAL": 50,
    "FATAL": 50,
    "ERROR": 40,
    "WARN": 30,
    "WARNING": 30,
    "INFO": 20,
    "DEBUG": 10,
    "NOTSET": 0,
}
LEVEL_NUMBERS: dict[str, int] = {
    "CRITICAL": 50,
    "FATAL": 50,
    "ERROR": 40,
    "WARN": 30,
    "WARNING": 30,
    "INFO": 20,
    "DEBUG": 10,
    "NOTSET": 0,
}


def Handler__level_named(name: str) -> int:
    if name in LEVEL_ATTRIBUTES:
        return LEVEL_ATTRIBUTES[name]
    if name in OTHER_ATTRIBUTES.split():
        raise TypeError(f"Level not an integer or a valid string: logging.{name}")
    raise AttributeError(f"module 'logging' has no attribute {name!r}")


def Handler__level_if_known(name: str) -> int | None:
    known = name in LEVEL_ATTRIBUTES or name in OTHER_ATTRIBUTES.split()
    return Handler__level_named(name) if known else None


def Handler__level_or(name: str, other: int) -> int:
    found = Handler__level_if_known(name)
    return other if found is None else found


def getLevelNamesMapping() -> dict[str, int]:
    return LEVEL_NUMBERS.copy()


def getLevelName(level: int) -> str:
    return LEVEL_NAMES[level] if level in LEVEL_NAMES else f"Level {level}"


def addLevelName(level: int, levelName: str) -> None:
    LEVEL_NAMES[level] = levelName
    LEVEL_NUMBERS[levelName] = level


def check_level(level: int | str) -> int:
    if isinstance(level, int):
        return level
    if level not in LEVEL_NUMBERS:
        raise ValueError(f"Unknown level: {level!r}")
    return LEVEL_NUMBERS[level]


class LogRecord:
    def __init__(self, *, ttw__name: str, ttw__levelno: int, ttw__message: str, ttw__template: str | None) -> None:
        now = time.time_ns()
        self.name: str = ttw__name
        self.levelno: int = ttw__levelno
        self.levelname: str = getLevelName(ttw__levelno)
        self.ttw__template: str = ttw__message if ttw__template is None else ttw__template
        self.message: str = ttw__message
        self.ttw__seconds: int = now // 1000000000
        self.created: float = now / 1e9
        self.msecs: float = float(now % 1000000000 // 1000000)

    @property
    def msg(self) -> str:
        return self.ttw__template

    @property
    def process(self) -> int:
        return os.getpid()

    @property
    def processName(self) -> str:
        return ttw__native_log_running(True)

    @property
    def threadName(self) -> str:
        return ttw__native_log_running(False)

    def getMessage(self) -> str:
        return self.message

    def __repr__(self) -> str:
        return f"<LogRecord: {self.name}, {self.levelno}, {self.message!r}>"


class Part:
    def __init__(self, text: str, field: str = "", conversion: str = "", spec: str = "") -> None:
        self.text: str = text
        self.field: str = field
        self.conversion: str = conversion
        self.spec: str = spec


def known_field(name: str) -> bool:
    return name in TEXT_FIELDS or name in INT_FIELDS or name in FLOAT_FIELDS


def refuse(what: str) -> NoReturn:
    raise NotImplementedError(f"a log format of typethon has no {what}")


def percent_part(name: str, given: str, kind: str) -> Part:
    size = given.lstrip("#0- +")
    marks = given[: len(given) - len(size)]
    whole = kind in "diuxXo"
    if not known_field(name) or kind == "" or kind not in "srdiuxXoeEfFgG":
        refuse(f"`%({name}){kind}`")
    if kind in "sr":
        side = "" if size == "" or size.startswith(".") else "<" if "-" in marks else ">"
        return Part("", name, kind, side + size)
    if name in TEXT_FIELDS or (whole and "." in size) or (name in FLOAT_FIELDS and kind in "xXo"):
        refuse(f"`%({name}){given}{kind}`")
    side = "<" if "-" in marks else "0" if "0" in marks else ""
    sign = "+" if "+" in marks else " " if " " in marks else ""
    other = "#" if "#" in marks else ""
    spec = f"<{sign}{other}{size}" if side == "<" else f"{sign}{other}{side}{size}"
    return Part("", name, "d" if whole else "f", spec + ("d" if kind in "iu" else kind))


def percent_parts(fmt: str) -> list[Part]:
    parts: list[Part] = []
    at = 0
    fields = 0
    start = fmt.find("%")
    while start >= 0:
        parts.append(Part(fmt[at:start]))
        close = fmt.find(")", start)
        if fmt[start + 1 : start + 2] == "%":
            parts.append(Part("%"))
            at = start + 2
        elif fmt[start + 1 : start + 2] == "(" and close >= 0:
            end = close + 1
            while end < len(fmt) and fmt[end] in "#0- +123456789.":
                end += 1
            parts.append(percent_part(fmt[start + 2 : close], fmt[close + 1 : end], fmt[end : end + 1]))
            fields += 1
            at = end + 1
        else:
            break
        start = fmt.find("%", at)
    if fields == 0 and (start < 0 or "%(" not in fmt[start:]):
        raise ValueError(f"Invalid format '{fmt}' for '%' style")
    if start >= 0:
        refuse("`%` but in `%(name)s` and `%%`")
    parts.append(Part(fmt[at:]))
    return parts


def sample(field: str, spec: str) -> str:
    if field in INT_FIELDS:
        return f"{1:{spec}}"
    return f"{1.5:{spec}}" if field in FLOAT_FIELDS else f"{field:{spec}}"


def check_spec(field: str, spec: str) -> None:
    if spec == "":
        return
    try:
        sample(field, spec)
    except ValueError:
        raise ValueError(f"invalid format: bad specifier: {spec!r}") from None


def brace_part(field: str) -> Part:
    named, _, spec = field.partition(":")
    name, mark, conversion = named.partition("!")
    if mark != "" and conversion not in ("r", "s", "a"):
        raise ValueError(f"invalid format: invalid conversion: {conversion!r}")
    if name == "" or not name.replace(".", "_").replace("[", "_").replace("]", "_").isidentifier():
        raise ValueError(f"invalid format: invalid field name/expression: {name!r}")
    if not known_field(name) or conversion == "a":
        refuse(f"`{{{field}}}`")
    check_spec("" if conversion != "" else name, spec)
    return Part("", name, conversion, spec)


def brace_parts(fmt: str) -> list[Part]:
    parts: list[Part] = []
    held: list[str] = []
    at = 0
    fields = 0
    while at < len(fmt):
        c = fmt[at]
        if c in "{}" and fmt[at + 1 : at + 2] == c:
            held.append(c)
            at += 2
        elif c == "}":
            raise ValueError("invalid format: Single '}' encountered in format string")
        elif c == "{":
            close = fmt.find("}", at)
            if close < 0:
                raise ValueError("invalid format: expected '}' before end of string")
            parts.append(Part("".join(held)))
            parts.append(brace_part(fmt[at + 1 : close]))
            held = []
            fields += 1
            at = close + 1
        else:
            held.append(c)
            at += 1
    if fields == 0:
        raise ValueError("invalid format: no fields")
    parts.append(Part("".join(held)))
    return parts


def name_end(fmt: str, at: int) -> int:
    end = at
    while end < len(fmt) and fmt[end].isascii() and (fmt[end] == "_" or fmt[end].isalnum()):
        end += 1
    return at if end > at and fmt[at].isdecimal() else end


def dollar_parts(fmt: str) -> list[Part]:
    parts: list[Part] = []
    at = 0
    fields = 0
    start = fmt.find("$")
    while start >= 0:
        parts.append(Part(fmt[at:start]))
        braced = fmt[start + 1 : start + 2] == "{"
        first = start + 2 if braced else start + 1
        end = name_end(fmt, first)
        if fmt[start + 1 : start + 2] == "$":
            parts.append(Part("$"))
            at = start + 2
        elif end == first or (braced and fmt[end : end + 1] != "}"):
            raise ValueError("invalid format: bare '$' not allowed")
        elif not known_field(fmt[first:end]):
            refuse(f"`${fmt[first:end]}`")
        else:
            parts.append(Part("", fmt[first:end]))
            fields += 1
            at = end + 1 if braced else end
        start = fmt.find("$", at)
    if fields == 0:
        raise ValueError("invalid format: no fields")
    parts.append(Part(fmt[at:]))
    return parts


def format_parts(fmt: str | None, style: str) -> list[Part]:
    if style not in ("%", "{", "$"):
        raise ValueError("Style must be one of: %,{,$")
    if fmt is None or fmt == "":
        return [Part("", "message")]
    if style == "%":
        return percent_parts(fmt)
    return brace_parts(fmt) if style == "{" else dollar_parts(fmt)


def aligned(text: str, part: Part) -> str:
    spec = part.spec
    return text if spec == "" else f"{text:{spec}}"


def as_text(part: Part) -> bool:
    return part.spec == "" or part.conversion in ("s", "r")


def int_text(number: int, part: Part) -> str:
    if as_text(part):
        return aligned(str(number), part)
    spec = part.spec
    return f"{float(number):{spec}}" if part.conversion == "f" else f"{number:{spec}}"


def float_text(number: float, part: Part) -> str:
    if as_text(part):
        return aligned(str(number), part)
    spec = part.spec
    return f"{int(number):{spec}}" if part.conversion == "d" else f"{number:{spec}}"


def text_field(name: str, record: LogRecord, stamp: str) -> str:
    if name == "message":
        return record.getMessage()
    if name == "asctime":
        return stamp
    if name == "levelname":
        return record.levelname
    if name == "name":
        return record.name
    return record.processName if name == "processName" else record.threadName


def filled(part: Part, record: LogRecord, stamp: str) -> str:
    if part.field == "":
        return part.text
    if part.field in INT_FIELDS:
        return int_text(record.levelno if part.field == "levelno" else record.process, part)
    if part.field in FLOAT_FIELDS:
        return float_text(record.created if part.field == "created" else record.msecs, part)
    text = text_field(part.field, record, stamp)
    return aligned(repr(text) if part.conversion == "r" else text, part)


class Formatter:
    def __init__(self, fmt: str | None = None, datefmt: str | None = None, style: str = "%") -> None:
        self.ttw__parts: list[Part] = format_parts(fmt, style)
        self.datefmt: str | None = datefmt

    def usesTime(self) -> bool:
        for part in self.ttw__parts:
            if part.field == "asctime":
                return True
        return False

    def formatTime(self, record: LogRecord, datefmt: str | None = None) -> str:
        if datefmt is None or datefmt == "":
            return f"{ttw__native_time_stamp(STAMP, record.ttw__seconds)},{int(record.msecs):03d}"
        return ttw__native_time_stamp(datefmt, record.ttw__seconds)

    def format(self, record: LogRecord) -> str:
        stamp = self.formatTime(record, self.datefmt) if self.usesTime() else ""
        return "".join([filled(part, record, stamp) for part in self.ttw__parts])


class Sink:
    def __init__(self, made: str, stream: int, path: str, mode: str) -> None:
        self.made: str = made
        self.stream: int = stream
        self.kept: int = -1
        self.path: str = path
        self.mode: str = mode
        self.level: int = 0
        self.name: str | None = None
        self.formatter: Formatter | None = None
        self.max_bytes: int = 0
        self.backups: int = 0
        self.closed: bool = False


class Output:
    def __init__(self, file: own[ttw__text_file]) -> None:
        self.file: ttw__text_file = file

    def tell(self: inout[Self]) -> int:
        return self.file.tell()

    def write(self: inout[Self], text: str) -> None:
        self.file.write(text)
        self.file.flush()


SINKS: list[Sink] = []
OUTPUTS: dict[int, Output] = {}


def opened(path: str, mode: str) -> Output:
    if mode == "a":
        return Output(open(path, "a"))
    if mode == "w":
        return Output(open(path, "w"))
    if mode == "x":
        return Output(open(path, "x"))
    raise ValueError(f"invalid mode: {mode!r}")


def absolute(path: str) -> str:
    kept: list[str] = []
    if not path.startswith("/"):
        kept.extend([part for part in os.getcwd().split("/") if part != ""])
    for part in path.split("/"):
        if part == "..":
            del kept[-1:]
        if part not in ("", ".", ".."):
            kept.append(part)
    return "/" + "/".join(kept)


def move(source: str, target: str) -> None:
    if not os.path.exists(source):
        return
    if os.path.exists(target):
        os.remove(target)
    os.rename(source, target)


def is_full(number: int, record: LogRecord) -> bool:
    size = OUTPUTS[number].tell()
    if size == 0 and KEEPS_EMPTY == 1:
        return False
    path = SINKS[number].path
    if not os.path.isfile(path) and os.path.exists(path):
        return False
    return size + len(shown_by(number, record)) + 1 >= SINKS[number].max_bytes


def roll(number: int) -> None:
    path = SINKS[number].path
    backups = SINKS[number].backups
    del OUTPUTS[number]
    if backups > 0:
        for i in range(backups - 1, 0, -1):
            move(f"{path}.{i}", f"{path}.{i + 1}")
        move(path, f"{path}.1")
    OUTPUTS[number] = opened(path, SINKS[number].mode)


def put_in_file(number: int, record: LogRecord) -> None:
    if number not in OUTPUTS:
        if SINKS[number].closed and SINKS[number].mode == "w":
            return
        OUTPUTS[number] = opened(SINKS[number].path, SINKS[number].mode)
    if SINKS[number].max_bytes > 0 and is_full(number, record):
        roll(number)
    line = shown_by(number, record) + "\n"
    OUTPUTS[number].write(line)


def put_in_stream(kept: int, line: str) -> None:
    if kept < 0:
        ttw__native_log_write(line)
    else:
        ttw__native_log_put(line, kept)


def shown_by(number: int, record: LogRecord) -> str:
    formatter = SINKS[number].formatter
    return record.getMessage() if formatter is None else formatter.format(record)


def handle(number: int, record: LogRecord) -> None:
    made = SINKS[number].made
    if made == "NullHandler":
        return
    try:
        if made == "StreamHandler":
            put_in_stream(SINKS[number].kept, shown_by(number, record) + "\n")
        else:
            put_in_file(number, record)
    except Exception as e:
        ttw__native_log_write(f"--- Logging error ---\n{type(e).__name__}: {e}\n")


def is_kind(made: str, kind: str) -> bool:
    if kind == "StreamHandler":
        return made != "NullHandler"
    return kind in ("Handler", made) or (kind == "FileHandler" and made == "RotatingFileHandler")


class Handler:
    def __init__(self, *, ttw__number: int) -> None:
        self.ttw__number: int = ttw__number

    def __eq__(self, other: Handler) -> bool:
        return self.ttw__number == other.ttw__number

    @property
    def level(self) -> int:
        return SINKS[self.ttw__number].level

    @property
    def name(self) -> str | None:
        return SINKS[self.ttw__number].name

    @name.setter
    def name(self, value: str | None) -> None:
        SINKS[self.ttw__number].name = value

    @property
    def formatter(self) -> borrow[Formatter | None]:
        return SINKS[self.ttw__number].formatter

    def get_name(self) -> str | None:
        return SINKS[self.ttw__number].name

    def set_name(self, name: str | None) -> None:
        SINKS[self.ttw__number].name = name

    @property
    def baseFilename(self) -> str:
        if not self.ttw__is_a("FileHandler"):
            raise AttributeError(f"'{SINKS[self.ttw__number].made}' object has no attribute 'baseFilename'")
        return SINKS[self.ttw__number].path

    def ttw__type_name(self) -> str:
        return SINKS[self.ttw__number].made

    def ttw__is_a(self, kind: str) -> bool:
        return is_kind(SINKS[self.ttw__number].made, kind)

    def setLevel(self, level: int | str) -> None:
        SINKS[self.ttw__number].level = check_level(level)

    def setFormatter(self, fmt: Formatter | None) -> None:
        if fmt is None:
            SINKS[self.ttw__number].formatter = None
        else:
            SINKS[self.ttw__number].formatter = copy.deepcopy(fmt)

    def format(self, record: LogRecord) -> str:
        return shown_by(self.ttw__number, record)

    def flush(self) -> None:
        return

    def close(self) -> None:
        SINKS[self.ttw__number].closed = True
        if self.ttw__number in OUTPUTS:
            del OUTPUTS[self.ttw__number]

    def __repr__(self) -> str:
        made = SINKS[self.ttw__number].made
        where = f"{SINKS[self.ttw__number].path} " if self.ttw__is_a("FileHandler") else ""
        if made == "StreamHandler":
            where = "<stdout> " if SINKS[self.ttw__number].stream == 1 else "<stderr> "
        return f"<{made} {where}({getLevelName(self.level)})>"


def added(sink: own[Sink]) -> Handler:
    SINKS.append(sink)
    return Handler(ttw__number=len(SINKS) - 1)


def to_file(sink: own[Sink], encoding: str | None, delay: bool) -> Handler:
    if encoding is not None and encoding.lower() not in ("utf-8", "utf8"):
        raise NotImplementedError(f"typethon writes a log file as UTF-8, not {encoding}")
    path = sink.path
    mode = sink.mode
    handler = added(sink)
    if not delay:
        OUTPUTS[handler.ttw__number] = opened(path, mode)
    return handler


def Handler__one_of(handler: Handler, kinds: str) -> bool:
    return any(is_kind(SINKS[handler.ttw__number].made, kind) for kind in kinds.split())


def Handler__on_stream(stream: int) -> Handler:
    kept = ttw__native_log_stream() if stream == 1 else -1
    sink = Sink("StreamHandler", 1 if kept >= 0 else 2, "", "")
    sink.kept = kept
    return added(sink)


def Handler__on_nothing() -> Handler:
    return added(Sink("NullHandler", 0, "", ""))


def Handler__on_file(filename: str, mode: str = "a", encoding: str | None = None, delay: bool = False) -> Handler:
    return to_file(Sink("FileHandler", 0, absolute(filename), mode), encoding, delay)


def Handler__on_rotating(  # noqa: PLR0913
    filename: str,
    mode: str = "a",
    maxBytes: int = 0,
    backupCount: int = 0,
    encoding: str | None = None,
    delay: bool = False,
) -> Handler:
    sink = Sink("RotatingFileHandler", 0, absolute(filename), "a" if maxBytes > 0 else mode)
    sink.max_bytes = maxBytes
    sink.backups = backupCount
    return to_file(sink, encoding, delay)


class Node:
    def __init__(self, name: str, parent: int, level: int) -> None:
        self.name: str = name
        self.parent: int = parent
        self.level: int = level
        self.propagate: bool = True
        self.disabled: bool = False
        self.handlers: list[Handler] = []


class Manager:
    def __init__(self) -> None:
        self.disable: int = 0


NODES: list[Node] = [Node("root", -1, 30)]
BY_NAME: dict[str, int] = {"root": 0}
MANAGER: Manager = Manager()


class Logger:
    def __init__(self, *, ttw__number: int) -> None:
        self.ttw__number: int = ttw__number

    def __eq__(self, other: Logger) -> bool:
        return self.ttw__number == other.ttw__number

    @property
    def name(self) -> str:
        return NODES[self.ttw__number].name

    @property
    def level(self) -> int:
        return NODES[self.ttw__number].level

    @property
    def parent(self) -> Logger | None:
        above = NODES[self.ttw__number].parent
        return None if above < 0 else Logger(ttw__number=above)

    @property
    def propagate(self) -> bool:
        return NODES[self.ttw__number].propagate

    @propagate.setter
    def propagate(self, value: bool) -> None:
        NODES[self.ttw__number].propagate = value

    @property
    def disabled(self) -> bool:
        return NODES[self.ttw__number].disabled

    @disabled.setter
    def disabled(self, value: bool) -> None:
        NODES[self.ttw__number].disabled = value

    @property
    def handlers(self) -> borrow[list[Handler]]:
        return NODES[self.ttw__number].handlers

    def setLevel(self, level: int | str) -> None:
        NODES[self.ttw__number].level = check_level(level)

    def getEffectiveLevel(self) -> int:
        at = self.ttw__number
        while at >= 0:
            if NODES[at].level != 0:
                return NODES[at].level
            at = NODES[at].parent
        return 0

    def isEnabledFor(self, level: int) -> bool:
        if NODES[self.ttw__number].disabled or MANAGER.disable >= level:
            return False
        return level >= self.getEffectiveLevel()

    def getChild(self, suffix: str) -> Logger:
        return getLogger(suffix if self.ttw__number == 0 else f"{self.name}.{suffix}")

    def addHandler(self, hdlr: Handler) -> None:
        if place_of(self.ttw__number, hdlr.ttw__number) < 0:
            NODES[self.ttw__number].handlers.append(hdlr)

    def removeHandler(self, hdlr: Handler) -> None:
        at = place_of(self.ttw__number, hdlr.ttw__number)
        if at >= 0:
            NODES[self.ttw__number].handlers.pop(at)

    def hasHandlers(self) -> bool:
        at = self.ttw__number
        while at >= 0:
            if len(NODES[at].handlers) > 0:
                return True
            at = next_above(at)
        return False

    def debug(self, msg: str) -> None:
        record_message(self, 10, msg)

    def info(self, msg: str) -> None:
        record_message(self, 20, msg)

    def warning(self, msg: str) -> None:
        record_message(self, 30, msg)

    def warn(self, msg: str) -> None:
        record_message(self, 30, msg)

    def error(self, msg: str) -> None:
        record_message(self, 40, msg)

    def exception(self, msg: str) -> None:
        record_message(self, 40, msg)

    def critical(self, msg: str) -> None:
        record_message(self, 50, msg)

    def fatal(self, msg: str) -> None:
        record_message(self, 50, msg)

    def log(self, level: int, msg: str) -> None:
        record_message(self, level, msg)

    def ttw__type_name(self) -> str:
        return "RootLogger" if self.ttw__number == 0 else "Logger"

    def __repr__(self) -> str:
        kind = self.ttw__type_name()
        return f"<{kind} {self.name} ({getLevelName(self.getEffectiveLevel())})>"


def next_above(at: int) -> int:
    return NODES[at].parent if NODES[at].propagate else -1


def place_of(logger: int, handler: int) -> int:
    for i in range(len(NODES[logger].handlers)):
        if NODES[logger].handlers[i].ttw__number == handler:
            return i
    return -1


def record_message(logger: Logger, level: int, message: str, template: str | None = None) -> None:
    if not logger.isEnabledFor(level):
        return
    record = LogRecord(ttw__name=logger.name, ttw__levelno=level, ttw__message=message, ttw__template=template)
    found = 0
    at = logger.ttw__number
    while at >= 0:
        for i in range(len(NODES[at].handlers)):
            number = NODES[at].handlers[i].ttw__number
            found += 1
            if level >= SINKS[number].level:
                handle(number, record)
        at = next_above(at)
    if found == 0 and level >= 30:
        ttw__native_log_write(message + "\n")


def nearest_above(name: str) -> int:
    above = name.rpartition(".")[0]
    while above != "":
        if above in BY_NAME and BY_NAME[above] != 0:
            return BY_NAME[above]
        above = above.rpartition(".")[0]
    return 0


def getLogger(name: str | None = None) -> Logger:
    if name is None or name == "":
        return Logger(ttw__number=0)
    if name in BY_NAME:
        return Logger(ttw__number=BY_NAME[name])
    number = len(NODES)
    NODES.append(Node(name, nearest_above(name), 0))
    BY_NAME[name] = number
    for i in range(1, number):
        if NODES[i].name.startswith(name + ".") and not NODES[NODES[i].parent].name.startswith(name):
            NODES[i].parent = number
    return Logger(ttw__number=number)


def Logger__prepared() -> Logger:
    if len(NODES[0].handlers) == 0:
        basicConfig()
    return Logger(ttw__number=0)


def first_handler(filename: str | None, filemode: str, encoding: str | None, stream: int) -> Handler:
    if filename is not None and stream != 0:
        raise ValueError("'stream' and 'filename' should not be specified together")
    if filename is None or filename == "":
        return Handler__on_stream(2 if stream == 0 else stream)
    return Handler__on_file(filename, filemode, encoding)


def clear_root() -> None:
    while len(NODES[0].handlers) > 0:
        last = NODES[0].handlers.pop(0)
        last.close()


def basicConfig(  # noqa: PLR0913
    *,
    filename: str | None = None,
    filemode: str = "a",
    format: str | None = None,
    datefmt: str | None = None,
    style: str = "%",
    level: int | str | None = None,
    stream: int = 0,
    handlers: list[Handler] | None = None,
    force: bool = False,
    encoding: str | None = None,
) -> None:
    if force:
        clear_root()
    if len(NODES[0].handlers) > 0:
        return
    if handlers is not None and (filename is not None or stream != 0):
        raise ValueError("'stream' or 'filename' should not be specified together with 'handlers'")
    chosen: list[Handler] = []
    if handlers is None:
        chosen.append(first_handler(filename, filemode, encoding, stream))
    else:
        chosen.extend(handlers)
    basic = "{levelname}:{name}:{message}" if style == "{" else "${levelname}:${name}:${message}"
    shape = format if format is not None else BASIC_FORMAT if style == "%" else basic
    formatter = Formatter(shape, datefmt, style)
    attach(chosen, formatter)
    if level is not None:
        NODES[0].level = check_level(level)


def attach(chosen: list[Handler], formatter: Formatter) -> None:
    root = Logger(ttw__number=0)
    for handler in chosen:
        if SINKS[handler.ttw__number].formatter is None:
            handler.setFormatter(formatter)
        root.addHandler(handler)


def disable(level: int | str = 50) -> None:
    MANAGER.disable = check_level(level)


def shutdown() -> None:
    for i in range(len(SINKS) - 1, -1, -1):
        Handler(ttw__number=i).close()


__all__ = [
    "BASIC_FORMAT",
    "CRITICAL",
    "DEBUG",
    "ERROR",
    "FATAL",
    "INFO",
    "NOTSET",
    "WARN",
    "WARNING",
    "Formatter",
    "Handler",
    "Handler__level_if_known",
    "Handler__level_named",
    "Handler__level_or",
    "Handler__on_file",
    "Handler__on_nothing",
    "Handler__on_rotating",
    "Handler__on_stream",
    "Handler__one_of",
    "LogRecord",
    "Logger",
    "Logger__prepared",
    "addLevelName",
    "basicConfig",
    "disable",
    "getLevelName",
    "getLevelNamesMapping",
    "getLogger",
    "shutdown",
]
