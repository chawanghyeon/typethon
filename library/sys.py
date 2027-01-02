from typing import Final, NamedTuple, NoReturn

__all__ = [
    "argv",
    "byteorder",
    "exit",
    "float_info",
    "getdefaultencoding",
    "getfilesystemencoding",
    "getrecursionlimit",
    "implementation",
    "intern",
    "maxsize",
    "platform",
    "stderr",
    "stdin",
    "stdout",
    "version",
    "version_info",
]
__lacks__ = {
    "__stderr__": "write `sys.stderr`, which is always the one of the system",
    "__stdin__": "write `sys.stdin`, which is always the one of the system",
    "__stdout__": "write `sys.stdout`, which is always the one of the system",
    "exc_info": "name the exception in the handler, as `except ValueError as e`",
    "executable": 'name the Python a program needs, as `subprocess.run(["python3", "tool.py"])`',
    "getsizeof": "leave the line out: a value has no header, and its size is that of its parts",
    "modules": "leave the line out: every module is found when the program is compiled",
    "path": "leave the line out: a file beside this one is imported by its name",
    "setrecursionlimit": "leave the line out: a call goes as deep as the stack is large",
}
__facts__ = {
    "byteorder": '"little"',
    "implementation.name": '"cpython"',
    "platform@linux": '"linux"',
    "platform@macos": '"darwin"',
    "version_info": '(3, 14, 0, "final", 0)',
    "version_info.major": "3",
    "version_info.minor": "14",
}


class VersionInfo(NamedTuple):
    major: int
    minor: int
    micro: int
    releaselevel: str
    serial: int


class FloatInfo(NamedTuple):
    max: float
    max_exp: int
    max_10_exp: int
    min: float
    min_exp: int
    min_10_exp: int
    dig: int
    mant_dig: int
    epsilon: float
    radix: int
    rounds: int


class Implementation:
    name: str

    def __init__(self, name: str) -> None:
        self.name: str = name


def args_count() -> int: ...


def args_at(at: int) -> str: ...


def platform_name() -> str: ...


byteorder: Final = "little"
maxsize: Final = 9223372036854775807
version: Final = "3.14.0 (typethon)"
argv: list[str] = [args_at(at) for at in range(args_count())]
platform: str = platform_name()
version_info: VersionInfo = VersionInfo(3, 14, 0, "final", 0)
implementation: Implementation = Implementation("cpython")
float_info: FloatInfo = FloatInfo(
    1.7976931348623157e308, 1024, 308, 2.2250738585072014e-308, -1021, -307, 15, 53, 2.220446049250313e-16, 2, 1
)


@property
def stdin() -> TextIO:
    return standard_stream(0)


@property
def stdout() -> TextIO:
    return standard_stream(1)


@property
def stderr() -> TextIO:
    return standard_stream(2)


def exit(status: int | str | None = None, /) -> NoReturn:
    if status is None:
        raise SystemExit
    raise SystemExit(status)


def getdefaultencoding() -> str:
    return "utf-8"


def getfilesystemencoding() -> str:
    return "utf-8"


def getrecursionlimit() -> int:
    return 1000


def intern(string: str, /) -> str:
    return string
