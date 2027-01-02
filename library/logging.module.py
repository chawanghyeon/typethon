from typing import Literal

from _logged import error_of
from typethon import Raw, borrow, own

__all__ = [
    "CRITICAL",
    "DEBUG",
    "ERROR",
    "FATAL",
    "INFO",
    "Logger",
    "NOTSET",
    "WARN",
    "WARNING",
    "critical",
    "debug",
    "error",
    "exception",
    "fatal",
    "getLevelName",
    "getLogger",
    "info",
    "log",
    "warning",
]
__lacks__ = {
    "FileHandler": "set it up in the Python code that calls the module, whose `logging` gets each record of the module",
    "Filter": "set it up in the Python code that calls the module, whose `logging` gets each record of the module",
    "Formatter": "set it up in the Python code that calls the module, whose `logging` gets each record of the module",
    "Handler": "set it up in the Python code that calls the module, whose `logging` gets each record of the module",
    "LogRecord": "set it up in the Python code that calls the module, whose `logging` gets each record of the module",
    "NullHandler": "set it up in the Python code that calls the module, whose `logging` gets each record of the module",
    "StreamHandler": "set it up in the Python code that calls the module, whose `logging` gets each record of the module",
    "addLevelName": "set it up in the Python code that calls the module, whose `logging` gets each record of the module",
    "basicConfig": "set it up in the Python code that calls the module, whose `logging` gets each record of the module",
    "disable": "set it up in the Python code that calls the module, whose `logging` gets each record of the module",
    "getLevelNamesMapping": "set it up in the Python code that calls the module, whose `logging` gets each record of the module",
    "root": "set it up in the Python code that calls the module, whose `logging` gets each record of the module",
    "shutdown": "set it up in the Python code that calls the module, whose `logging` gets each record of the module",
}

CRITICAL = 50
FATAL = 50
ERROR = 40
WARNING = 30
WARN = 30
INFO = 20
DEBUG = 10
NOTSET = 0


def raw_caller() -> Raw[int]: ...


def place_file(at: Raw[int]) -> str: ...


def place_line(at: Raw[int]) -> int: ...


def place_func(at: Raw[int]) -> str: ...


def python_part(name: str) -> PackageObject:
    return package_read(package_import("logging", "logging"), name)


def no_args() -> list[PackageObject]:
    return []


@handle
class Logger:
    def __init__(self, at: own[PackageObject]) -> None:
        self.__at: Cell[PackageObject] = cell(at)

    @inner
    def python(self) -> borrow[PackageObject]:
        return self.__at.at()

    def __eq__(self, other: Logger) -> bool:
        return self.name == other.name

    @property
    def name(self) -> str:
        return str_of_package(package_read(self.python(), "name"), "str")

    @property
    def level(self) -> int:
        return int_of_package(package_read(self.python(), "level"), "int")

    @property
    def disabled(self) -> bool:
        return bool_of_package(package_read(self.python(), "disabled"), "bool")

    def setLevel(self, level: int | str) -> None:
        given = package_of_int(level) if isinstance(level, int) else package_of_str(level)
        package_call(package_read(self.python(), "setLevel"), [given], "")

    def getEffectiveLevel(self) -> int:
        return int_of_package(package_call(package_read(self.python(), "getEffectiveLevel"), no_args(), ""), "int")

    def isEnabledFor(self, level: int) -> bool:
        return bool_of_package(package_call(package_read(self.python(), "isEnabledFor"), [package_of_int(level)], ""), "bool")

    def hasHandlers(self) -> bool:
        return bool_of_package(package_call(package_read(self.python(), "hasHandlers"), no_args(), ""), "bool")

    def getChild(self, suffix: str) -> Logger:
        return Logger(package_call(package_read(self.python(), "getChild"), [package_of_str(suffix)], ""))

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
        return f"<Logger {self.name} ({getLevelName(self.getEffectiveLevel())})>"


def written(
    logger: Logger,
    level: int,
    said: own[tuple[str, str | None]],
    place: Raw[int],
    error: BaseException | None,
    extra: own[dict[str, Any] | None],
) -> None:
    text, _ = said
    given = [package_read(logger.python(), "name"), package_of_int(level), package_of_str(place_file(place))]
    given.append(package_of_int(place_line(place)))
    given.append(package_of_str(text))
    given.append(package_of_none())
    given.append(package_of_none() if error is None else exc_info(error))
    given.append(package_of_str(place_func(place)))
    given.append(package_of_none() if extra is None else package_of_any(extra))
    record = package_call(package_read(logger.python(), "makeRecord"), given, "")
    package_call(package_read(logger.python(), "handle"), [record], "")


def exc_info(error: BaseException) -> PackageObject:
    made = package_error(error)
    return package_of_many((package_read(made, "__class__"), made, package_read(made, "__traceback__")))


def getLogger(name: str | None = None) -> Logger:
    given = package_of_none() if name is None else package_of_str(name)
    return Logger(package_call(python_part("getLogger"), [given], ""))


def getLevelName(level: int) -> str:
    return str_of_package(package_call(python_part("getLevelName"), [package_of_int(level)], ""), "str")


def prepared() -> Logger:
    root = getLogger()
    if not root.hasHandlers():
        package_call(python_part("basicConfig"), no_args(), "")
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
