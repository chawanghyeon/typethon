from collections.abc import Callable

from typethon import own

__all__ = []


def py_argument(args: int, at: int) -> int: ...


def py_function(about: str, held: Raw[Callable[[int], int]]) -> int: ...


def py_offer(name: str, of: int) -> int: ...


def py_home(is_hidden: bool) -> int: ...


def outside_call(held: Raw[Callable[[int], int]], args: int) -> int:
    return raw_at(held, 0)(args)


def outside_end(held: Raw[Callable[[int], int]]) -> None:
    raw_drop(held, 0)
    raw_free(held)


def outside_function(about: str, call: own[Callable[[int], int]]) -> PackageObject:
    held: Raw[Callable[[int], int]] = raw_new(1)
    raw_put(held, 0, call)
    made = py_function(about, held)
    if made == 0:
        outside_end(held)
    return package(made)


def outside_offer(name: str, of: PackageObject) -> None:
    package_done(py_offer(name, of.at))


def outside_absent(args: int, at: int) -> bool:
    given = py_argument(args, at)
    if given != 0:
        py_end(given)
    return given == 0


def outside_argument(args: int, at: int) -> PackageObject:
    return PackageObject(py_argument(args, at))


def outside_result(of: PackageObject) -> int:
    return py_share(of.at)


def outside_back_list(args: int, at: int, now: PackageObject) -> None:
    nothing = package_of_none()
    package_put(outside_argument(args, at), package_slice(nothing, nothing, nothing), now)


def outside_back_other(args: int, at: int, now: PackageObject) -> None:
    of = outside_argument(args, at)
    none: list[PackageObject] = []
    package_call(package_read(of, "clear"), none, "")
    package_call(package_read(of, "update"), [now], "")


def outside_run(source: str, home: PackageObject, names: PackageObject) -> None:
    package_call(package_part("builtins", "builtins", "exec"), [package_of_str(source), home, names], "")


def outside_shell(about: list[str], values: list[PackageObject], lasts: bool) -> PackageObject:
    home, hidden = package(py_home(False)), package(py_home(True))
    key = package_of_str(about[0])
    if not package_holds(key, hidden):
        names = about[3].split()
        start = len(values) - len(names)
        for at, name in enumerate(names):
            package_put(home, package_of_str(name), values[start + at])
        outside_run(about[1], home, home)
        outside_run(about[2], home, hidden)
        made = package_call(package_read(hidden, "pop"), [package_of_str("tt_make")], "")
        if lasts:
            made = package_call(made, values[:start], "")
        package_put(hidden, key, made)
    made = package_call(package_read(hidden, "get"), [key], "")
    if lasts:
        return made
    return package_call(made, values[: len(values) - len(about[3].split())], "")
