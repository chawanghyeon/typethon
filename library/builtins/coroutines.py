from collections.abc import Generator

from typethon import own

__all__ = []


def py_awaited(of: int) -> int: ...


def py_step(steps: int) -> int: ...


def py_turn() -> int: ...


def py_interrupt(error: int) -> int: ...


def py_coroutine(name: str, frame: Raw[Generator[PackageObject, None, PackageObject]]) -> int: ...


def package_awaited(of: PackageObject) -> Generator[None, None, PackageObject]:
    steps = package(py_awaited(of.at))
    while package_done(py_step(steps.at)) != 0:
        yield
    return package(py_turn())


async def package_exited(of: PackageObject, error: BaseException | None) -> bool:
    if error is None:
        await package(py_exit(of.at, 0, True))
        return False
    made = package_error(error)
    return bool(await package(py_exit(of.at, made.at, True)))


def outside_waits[T](frame: own[Generator[None, None, T]]) -> Generator[PackageObject, None, T]:
    while frame.step():
        try:
            yield package(py_turn())
        except BaseException as error:
            sent = package_error(error)
            py_interrupt(sent.at)
    return frame.answer()


def outside_coroutine(name: str, frame: own[Generator[PackageObject, None, PackageObject]]) -> PackageObject:
    held: Raw[Generator[PackageObject, None, PackageObject]] = raw_new(1)
    raw_put(held, 0, frame)
    return package(py_coroutine(name, held))
