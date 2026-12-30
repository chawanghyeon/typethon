from typing import NoReturn

from typethon import own

__all__ = [
    "ArithmeticError",
    "AssertionError",
    "AttributeError",
    "BaseException",
    "BufferError",
    "ConnectionError",
    "EOFError",
    "Exception",
    "ExceptionGroup",
    "FileExistsError",
    "FileNotFoundError",
    "FloatingPointError",
    "GeneratorExit",
    "ImportError",
    "IndexError",
    "KeyError",
    "KeyboardInterrupt",
    "LookupError",
    "MemoryError",
    "NameError",
    "NotImplementedError",
    "OSError",
    "OverflowError",
    "PermissionError",
    "RecursionError",
    "RuntimeError",
    "StopAsyncIteration",
    "StopIteration",
    "TimeoutError",
    "TypeError",
    "UnicodeError",
    "ValueError",
    "ZeroDivisionError",
]


class BaseException:
    def __init__(self, text: str = "", quoted: str | None = "()") -> None:
        self.__text: str = text
        self.__quoted: str | None = quoted

    def __str__(self) -> str:
        return self.__text

    def __repr__(self) -> str:
        quoted = self.__quoted
        return raw_name(self) + (f"({self.__text!r})" if quoted is None else quoted)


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
    pass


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
    pass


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


class TimeoutError(OSError):
    pass


class UnicodeError(ValueError):
    pass


class KeyboardInterrupt(BaseException):
    pass


class GeneratorExit(BaseException):
    pass


def fail_too_big() -> NoReturn:
    raise OverflowError("integer result does not fit in 64 bits")


def fail_int_by_zero() -> NoReturn:
    raise ZeroDivisionError("integer division or modulo by zero")


def fail_modulo_by_zero() -> NoReturn:
    raise ZeroDivisionError("integer modulo by zero")


def fail_float_by_zero() -> NoReturn:
    raise ZeroDivisionError("float division by zero")


def fail_too_deep() -> NoReturn:
    raise RecursionError("maximum recursion depth exceeded")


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


class ExceptionGroup(Exception):
    message: str
    exceptions: tuple[BaseException, ...]

    def __init__(self, message: str, exceptions: own[list[BaseException]]) -> None:
        count = len(exceptions)
        if count == 0:
            raise ValueError("second argument (exceptions) must be a non-empty sequence")
        super().__init__(f"{message} ({count} sub-exception{'' if count == 1 else 's'})")
        self.message = message
        self.exceptions = tuple_of(exceptions)
