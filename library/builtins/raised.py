from collections.abc import Callable

from typethon import own

__all__ = []


def py_error_put(at: int, of: int, way: Raw[Way]) -> int: ...


def py_error_at(back: int) -> int: ...


def py_error_kind(of: int) -> int: ...


def py_error_way(at: int) -> Raw[Way]: ...


def py_error_args(text: str, quoted: str) -> int: ...


def py_error_plain(of: int) -> str: ...


def py_chained(of: int, other: int, is_cause: bool) -> int: ...


class Way:
    def __init__(
        self,
        names: own[list[str]],
        fits: own[Callable[[BaseException], bool]],
        sends: own[Callable[[BaseException], list[PackageObject]]],
        reads: own[Callable[[list[PackageObject]], BaseException]],
    ) -> None:
        self.names: list[str] = names
        self.fits: Callable[[BaseException], bool] = fits
        self.sends: Callable[[BaseException], list[PackageObject]] = sends
        self.reads: Callable[[list[PackageObject]], BaseException] = reads


def outside_error(at: int, about: list[str], parts: list[PackageObject], way: own[Way]) -> None:
    made = outside_made(about, parts)
    held: Raw[Way] = raw_new(1)
    raw_put(held, 0, way)
    py_error_put(at, made.at, held)


def outside_error_known(at: int, of: PackageObject, way: own[Way]) -> None:
    held: Raw[Way] = raw_new(1)
    raw_put(held, 0, way)
    py_error_put(at, of.at, held)


def error_of_way(of: PackageObject, way: Way) -> BaseException:
    error = way.reads([package_read(of, name) for name in way.names])
    error._BaseException__text = py_error_plain(of.at)
    error._BaseException__quoted = py_error_text(of.at, True)
    error._BaseException__origin = Origin(py_share(of.at), py_class_name(of.at))
    return error


def error_way(error: BaseException) -> int:
    back = 0
    at = py_error_at(back)
    while at >= 0 and not raw_at(py_error_way(at), 0).fits(error):
        back += 1
        at = py_error_at(back)
    return at


def error_filled(of: PackageObject, error: BaseException, way: Way) -> None:
    quoted = error._BaseException__quoted
    args = package(py_error_args(error._BaseException__text, "" if quoted is None else quoted))
    package_write(of, "args", args)
    for name, part in zip(way.names, way.sends(error)):
        try:
            package_write(of, name, part)
        except AttributeError:
            pass


def error_sent(error: BaseException) -> PackageObject | None:
    at = error_way(error)
    if at < 0:
        return None
    kind = outside_type(at)
    made = package_call(package_read(kind, "__new__"), [kind], "")
    error_filled(made, error, raw_at(py_error_way(at), 0))
    return made


def outside_error_start(of: PackageObject, error: BaseException) -> None:
    error_filled(of, error, raw_at(py_error_way(error_way(error)), 0))


def outside_error_read(of: PackageObject, kind: PackageObject, wanted: str) -> BaseException:
    if package_done(py_catches(of.at, kind.at)) == 0:
        not_expected(of, wanted)
    return error_from(py_share(of.at))


def error_chained(error: BaseException) -> PackageObject:
    made = package_error(error)
    context = error.__context__
    if context is not None:
        before = error_chained(context)
        py_chained(made.at, before.at, False)
    cause = error.__cause__
    if cause is not None:
        source = error_chained(cause)
        py_chained(made.at, source.at, True)
    if error.__suppress_context__:
        package_write(made, "__suppress_context__", package_of_bool(True))
    return made


def outside_left(held: Raw[BaseException]) -> int:
    made = error_chained(raw_at(held, 0))
    return py_share(made.at)
