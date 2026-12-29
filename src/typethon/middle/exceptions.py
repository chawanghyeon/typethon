from collections.abc import Mapping

EXCEPTIONS: Mapping[str, tuple[str, ...]] = {
    "BaseException": (),
    "Exception": ("BaseException",),
    "ArithmeticError": ("Exception",),
    "ZeroDivisionError": ("ArithmeticError",),
    "OverflowError": ("ArithmeticError",),
    "LookupError": ("Exception",),
    "IndexError": ("LookupError",),
    "KeyError": ("LookupError",),
    "ValueError": ("Exception",),
    "TypeError": ("Exception",),
    "AssertionError": ("Exception",),
    "RuntimeError": ("Exception",),
    "NotImplementedError": ("RuntimeError",),
    "RecursionError": ("RuntimeError",),
    "MemoryError": ("Exception",),
    "BufferError": ("Exception",),
    "StopIteration": ("Exception",),
    "StopAsyncIteration": ("Exception",),
    "UnicodeError": ("ValueError",),
    "UnicodeDecodeError": ("UnicodeError",),
    "UnicodeEncodeError": ("UnicodeError",),
    "EOFError": ("Exception",),
    "ImportError": ("Exception",),
    "ModuleNotFoundError": ("ImportError",),
    "OSError": ("Exception",),
    "FileNotFoundError": ("OSError",),
    "FileExistsError": ("OSError",),
    "PermissionError": ("OSError",),
    "IsADirectoryError": ("OSError",),
    "NotADirectoryError": ("OSError",),
    "ConnectionError": ("OSError",),
    "BrokenPipeError": ("ConnectionError",),
    "ConnectionAbortedError": ("ConnectionError",),
    "ConnectionRefusedError": ("ConnectionError",),
    "ConnectionResetError": ("ConnectionError",),
    "ProcessLookupError": ("OSError",),
    "BlockingIOError": ("OSError",),
    "CancelledError": ("BaseException",),
    "GeneratorExit": ("BaseException",),
    "SystemExit": ("BaseException",),
    "KeyboardInterrupt": ("BaseException",),
    "TimeoutError": ("OSError",),
    "AttributeError": ("Exception",),
    "Warning": ("Exception",),
    "UserWarning": ("Warning",),
    "DeprecationWarning": ("Warning",),
    "PendingDeprecationWarning": ("Warning",),
    "RuntimeWarning": ("Warning",),
    "SyntaxWarning": ("Warning",),
    "FutureWarning": ("Warning",),
    "ImportWarning": ("Warning",),
    "UnicodeWarning": ("Warning",),
    "BytesWarning": ("Warning",),
    "ResourceWarning": ("Warning",),
    "EncodingWarning": ("Warning",),
    "BaseExceptionGroup": ("BaseException",),
    "ExceptionGroup": ("BaseExceptionGroup", "Exception"),
}


ONE_BASE: Mapping[str, tuple[str, ...]] = {}


class Exceptions(dict[str, str]):
    def __init__(
        self,
        own: Mapping[str, str],
        known: Mapping[str, tuple[str, ...]] = EXCEPTIONS,
        beside: Mapping[str, tuple[str, ...]] = ONE_BASE,
    ) -> None:
        super().__init__(own)
        self.known = known
        self.beside = beside

    def every(self) -> list[str]:
        return [*self.known, *self]

    def holds(self, name: str) -> bool:
        return name in self or name in self.known

    def bases_of(self, name: str) -> tuple[str, ...]:
        return (self[name], *self.beside.get(name, ())) if name in self else self.known.get(name, ())


def ancestors(name: str, exceptions: Exceptions) -> list[str]:
    line, beside = [name], list[str]()
    while bases := exceptions.bases_of(line[-1]):
        line.append(bases[0])
        beside += bases[1:]
    further = [above for base in beside for above in ancestors(base, exceptions)]
    return list(dict.fromkeys(line + further))


def may_be_both(first: str, second: str, exceptions: Exceptions) -> bool:
    return any({first, second} <= set(ancestors(name, exceptions)) for name in exceptions.every())
