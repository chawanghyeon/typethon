from typing import Literal

from _warned import made, place_file, place_line, raw_caller, raw_caller_above
from typethon import own

__all__ = ["warn", "warn_explicit"]
__lacks__ = {
    "catch_warnings": "write it in the Python code that calls the module, whose `warnings` shows each warning of the module",
    "filters": "write it in the Python code that calls the module, whose `warnings` shows each warning of the module",
    "filterwarnings": "write it in the Python code that calls the module, whose `warnings` shows each warning of the module",
    "formatwarning": "write it in the Python code that calls the module, whose `warnings` shows each warning of the module",
    "resetwarnings": "write it in the Python code that calls the module, whose `warnings` shows each warning of the module",
    "showwarning": "write it in the Python code that calls the module, whose `warnings` shows each warning of the module",
    "simplefilter": "write it in the Python code that calls the module, whose `warnings` shows each warning of the module",
    "deprecated": "write `warnings.warn(text, DeprecationWarning, stacklevel=2)` as the first line of the function",
}


def py_home(is_hidden: bool) -> int: ...


def sent(error: own[Warning], filename: str, lineno: int) -> None:
    shown = package_import("warnings", "warnings")
    given = package_error(error)
    if filename == "":
        package_call(package_read(shown, "warn"), [given], "")
        return
    home = package(py_home(False))
    empty: list[PackageObject] = []
    seen = package_call(
        package_read(home, "setdefault"), [package_of_str("__warningregistry__"), package_of_rows(empty)], ""
    )
    place = [package_read(given, "__class__"), package_of_str(filename), package_of_int(lineno)]
    name = package_call(package_read(home, "get"), [package_of_str("__name__")], "")
    package_call(package_read(shown, "warn_explicit"), [given, *place, name, seen], "")


def warn[W: Warning = UserWarning](
    message: own[str | Warning], category: type[W] = None, stacklevel: Literal[1] = 1
) -> None:
    at = raw_caller()
    sent(made(message, W), place_file(at), place_line(at))


def warn__stacklevel[W: Warning = UserWarning](
    message: own[str | Warning], category: type[W] = None, stacklevel: Literal[1, 2] = 1
) -> None:
    at = raw_caller_above()
    sent(made(message, W), place_file(at), place_line(at))


def warn_explicit[W: Warning](message: own[str | Warning], category: type[W], filename: str, lineno: int) -> None:
    shown = package_import("warnings", "warnings")
    given = package_error(made(message, W))
    place = [package_read(given, "__class__"), package_of_str(filename), package_of_int(lineno)]
    package_call(package_read(shown, "warn_explicit"), [given, *place], "")
