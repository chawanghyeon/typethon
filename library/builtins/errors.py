from typing import NoReturn, Self

from typethon import inout, own

__all__ = [
    "ArithmeticError",
    "AssertionError",
    "AttributeError",
    "BaseException",
    "BlockingIOError",
    "BrokenPipeError",
    "BufferError",
    "BytesWarning",
    "ChildProcessError",
    "ConnectionAbortedError",
    "ConnectionError",
    "ConnectionRefusedError",
    "ConnectionResetError",
    "DeprecationWarning",
    "EOFError",
    "EncodingWarning",
    "Exception",
    "FileExistsError",
    "FileNotFoundError",
    "FloatingPointError",
    "FutureWarning",
    "GeneratorExit",
    "ImportError",
    "ImportWarning",
    "IndentationError",
    "IndexError",
    "InterruptedError",
    "IsADirectoryError",
    "KeyError",
    "KeyboardInterrupt",
    "LookupError",
    "MemoryError",
    "ModuleNotFoundError",
    "NameError",
    "NotADirectoryError",
    "NotImplementedError",
    "OSError",
    "OverflowError",
    "PendingDeprecationWarning",
    "PermissionError",
    "ProcessLookupError",
    "RecursionError",
    "ReferenceError",
    "ResourceWarning",
    "RuntimeError",
    "RuntimeWarning",
    "StopAsyncIteration",
    "StopIteration",
    "SyntaxError",
    "SyntaxWarning",
    "SystemError",
    "SystemExit",
    "TabError",
    "TimeoutError",
    "TypeError",
    "UnboundLocalError",
    "UnicodeError",
    "UnicodeWarning",
    "UserWarning",
    "ValueError",
    "Warning",
    "ZeroDivisionError",
    "exit",
    "quit",
]


def origin_end(at: int) -> int: ...


class Origin:
    def __init__(self, at: int, name: str) -> None:
        self.at: int = at
        self.name: str = name

    @inner
    def __del__(self: inout[Self]) -> None:
        if self.at != 0:
            origin_end(self.at)


def no_origin() -> Origin:
    return Origin(0, "")


class BaseException:
    def __init__(self, text: str = "", quoted: str | None = "()") -> None:
        self.__text: str = text
        self.__quoted: str | None = quoted
        self.__holders: int = 0
        self.__exit: int = 0
        self.__origin: Origin = no_origin()
        self.__trace: str = ""
        self.__cause__: BaseException | None = None
        self.__context__: BaseException | None = None
        self.__suppress_context__: bool = False
        self.__notes: list[str] = []

    @property
    def args(self) -> tuple[str, ...]:
        quoted = self.__quoted
        if quoted is None:
            return (self.__text,)
        if quoted == "()":
            return ()
        raise NotImplementedError("the args of an exception are read only where its one argument is a text")

    @inner
    def __shown_args(self) -> str:
        quoted = self.__quoted
        return f"({self.__text!r},)" if quoted is None else quoted

    @property
    def __notes__(self) -> list[str]:
        if not self.__notes:
            raise AttributeError(f"'{raw_name(self)}' object has no attribute '__notes__'")
        return self.__notes.copy()

    @inner
    def __has_notes(self) -> bool:
        return len(self.__notes) > 0

    def add_note(self: inout[Self], note: str) -> None:
        self.__notes.append(note)

    def __str__(self) -> str:
        return self.__text

    def __repr__(self) -> str:
        shown = self.__shown_args()
        return error_name(self) + (shown[:-2] + ")" if shown.endswith(",)") else shown)


def error_name(error: BaseException) -> str:
    return error._BaseException__origin.name or type(error).__name__


def last_words(error: inout[BaseException]) -> None:
    try:
        said = str(error)
    except BaseException:
        said = "<exception str() failed>"
    error._BaseException__text = said


def cut_from(errors: BaseException, error: BaseException) -> None:
    at = errors
    while True:
        after = at.__context__
        if after is None:
            return
        if raw_is(after, error):
            at.__context__ = None
            return
        at = after


def join_errors(error: BaseException, before: BaseException) -> None:
    if raw_is(error, before):
        return
    cut_from(before, error)
    at = error
    while True:
        after = at.__context__
        if after is None:
            at.__context__ = before
            return
        if raw_is(after, before):
            return
        at = after


def cause_error(error: BaseException, cause: BaseException | None) -> None:
    error.__cause__ = cause
    error.__suppress_context__ = True


class Exception(BaseException):
    pass


class ArithmeticError(Exception):
    pass


class AssertionError(Exception):
    pass


class AttributeError(Exception):
    pass


class BufferError(Exception):
    pass


class EOFError(Exception):
    pass


class ImportError(Exception):
    pass


class LookupError(Exception):
    pass


class MemoryError(Exception):
    pass


class NameError(Exception):
    pass


class OSError(Exception):
    errno: int | None
    strerror: str | None
    filename: str | None
    filename2: str | None

    def __init__(
        self, errno: int | str | None = None, strerror: str | None = None, filename: str | None = None
    ) -> None:
        self.errno = None
        self.strerror = strerror
        self.filename = filename
        self.filename2 = None
        if strerror is not None:
            if isinstance(errno, int):
                self.errno = errno
            self._BaseException__quoted = f"({errno!r}, {strerror!r})"
            place = "" if filename is None else f": {filename!r}"
            self._BaseException__text = f"[Errno {errno}] {strerror}{place}"


def os_error_text(code: int) -> str: ...


def os_error_kind(code: int) -> int: ...


def interrupt_told() -> bool: ...


def raw_interrupted() -> bool: ...


def interrupts_heard() -> None: ...


def hear_interrupts() -> None:
    interrupts_heard()


def stop_told() -> None:
    if interrupt_told():
        raise KeyboardInterrupt()


def heed_interrupt() -> None:
    if raw_interrupted():
        stop_told()


def os_error(code: int, text: str, name: str | None = None) -> OSError:
    if code == 4:
        heed_interrupt()
    match os_error_kind(code):
        case 1:
            return FileNotFoundError(code, text, name)
        case 2:
            return PermissionError(code, text, name)
        case 3:
            return FileExistsError(code, text, name)
        case 4:
            return IsADirectoryError(code, text, name)
        case 5:
            return NotADirectoryError(code, text, name)
        case 6:
            return InterruptedError(code, text, name)
        case 7:
            return BrokenPipeError(code, text, name)
        case 8:
            return BlockingIOError(code, text, name)
        case 9:
            return ConnectionAbortedError(code, text, name)
        case 10:
            return ConnectionRefusedError(code, text, name)
        case 11:
            return ConnectionResetError(code, text, name)
        case 12:
            return TimeoutError(code, text, name)
        case 13:
            return ChildProcessError(code, text, name)
        case 14:
            return ProcessLookupError(code, text, name)
        case _:
            return OSError(code, text, name)


def os_error_of_two(code: int, name: str, other: str) -> OSError:
    made = os_error(code, os_error_text(code), name)
    made.filename2 = other
    made._BaseException__text = f"{made._BaseException__text} -> {other!r}"
    return made


class RuntimeError(Exception):
    pass


class StopIteration(Exception):
    pass


class StopAsyncIteration(Exception):
    pass


class TypeError(Exception):
    pass


class ValueError(Exception):
    pass


class FloatingPointError(ArithmeticError):
    pass


class OverflowError(ArithmeticError):
    pass


class ZeroDivisionError(ArithmeticError):
    pass


class IndexError(LookupError):
    pass


class KeyError(LookupError):
    def __str__(self) -> str:
        text = self._BaseException__text
        return repr(text) if self._BaseException__quoted is None else text


class NotImplementedError(RuntimeError):
    pass


class RecursionError(RuntimeError):
    pass


class FileNotFoundError(OSError):
    pass


class FileExistsError(OSError):
    pass


class PermissionError(OSError):
    pass


class ConnectionError(OSError):
    pass


class BrokenPipeError(ConnectionError):
    pass


class ConnectionAbortedError(ConnectionError):
    pass


class ConnectionRefusedError(ConnectionError):
    pass


class ConnectionResetError(ConnectionError):
    pass


class BlockingIOError(OSError):
    pass


class ChildProcessError(OSError):
    pass


class InterruptedError(OSError):
    pass


class IsADirectoryError(OSError):
    pass


class NotADirectoryError(OSError):
    pass


class ProcessLookupError(OSError):
    pass


class TimeoutError(OSError):
    pass


class UnicodeError(ValueError):
    pass


class KeyboardInterrupt(BaseException):
    pass


class SystemExit(BaseException):
    code: int | str | None

    def __init__(self, code: int | str | None = None) -> None:
        self.code = code
        self._BaseException__exit = 2 if code is None else 1 if isinstance(code, str) else 2 + code % 256


def exit(code: int | str | None = None) -> NoReturn:
    if code is None:
        raise SystemExit
    raise SystemExit(code)


def quit(code: int | str | None = None) -> NoReturn:
    if code is None:
        raise SystemExit
    raise SystemExit(code)


class GeneratorExit(BaseException):
    pass


def fail_too_big() -> NoReturn:
    raise OverflowError("integer result does not fit in 64 bits")


def fail_index(text: str) -> NoReturn:
    raise IndexError(text)


def fail_int_by_zero() -> NoReturn:
    raise ZeroDivisionError("integer division or modulo by zero")


def fail_modulo_by_zero() -> NoReturn:
    raise ZeroDivisionError("integer modulo by zero")


def fail_float_by_zero() -> NoReturn:
    raise ZeroDivisionError("float division by zero")


def fail_too_deep() -> NoReturn:
    raise RecursionError("maximum recursion depth exceeded")


def module_loads() -> bool: ...


def fail_too_early() -> None:
    if module_loads():
        raise NameError("this function reads a value that the module has not loaded yet")


def fail_unpack(count: int, wanted: int, is_open: bool) -> None:
    if count < wanted:
        least = "at least " if is_open else ""
        raise ValueError(f"not enough values to unpack (expected {least}{wanted}, got {count})")
    if count > wanted and not is_open:
        raise ValueError(f"too many values to unpack (expected {wanted})")


def fail_no_member(shown: str, name: str) -> NoReturn:
    raise ValueError(f"{shown} is not a valid {name}")


def fail_no_name(shown: str, name: str) -> NoReturn:
    raise KeyError(shown[1:-1])


class ModuleNotFoundError(ImportError):
    pass


class UnboundLocalError(NameError):
    pass


class ReferenceError(Exception):
    pass


class SystemError(Exception):
    pass


class SyntaxError(Exception):
    pass


class IndentationError(SyntaxError):
    pass


class TabError(IndentationError):
    pass


class Warning(Exception):
    pass


class BytesWarning(Warning):
    pass


class DeprecationWarning(Warning):
    pass


class EncodingWarning(Warning):
    pass


class FutureWarning(Warning):
    pass


class ImportWarning(Warning):
    pass


class PendingDeprecationWarning(Warning):
    pass


class ResourceWarning(Warning):
    pass


class RuntimeWarning(Warning):
    pass


class SyntaxWarning(Warning):
    pass


class UnicodeWarning(Warning):
    pass


class UserWarning(Warning):
    pass
