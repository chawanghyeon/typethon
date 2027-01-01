from collections.abc import Callable, Generator

from typethon import own

__all__ = []


def py_frames(about: str, make: Raw[Callable[[int], Generator[PackageObject, None, PackageObject]]], waits: bool) -> int: ...


def frame_begin(make: Raw[Callable[[int], Generator[PackageObject, None, PackageObject]]], args: int) -> Raw[Generator[PackageObject, None, PackageObject]]:
    frame: Raw[Generator[PackageObject, None, PackageObject]] = raw_new(1)
    raw_put(frame, 0, raw_at(make, 0)(args))
    try:
        raw_at(frame, 0).step()
    except BaseException:
        frame_end(frame)
        raise
    return frame


def frame_step(frame: Raw[Generator[PackageObject, None, PackageObject]], thrown: int) -> int:
    if thrown != 0:
        put_thrown(error_from(py_share(thrown)))
        if not raw_throw(raw_at(frame, 0).frame):
            return 0
    elif not raw_at(frame, 0).step():
        return 0
    return outside_result(raw_at(frame, 0).given())


def frame_answer(frame: Raw[Generator[PackageObject, None, PackageObject]]) -> int:
    return outside_result(raw_at(frame, 0).answer())


def frame_end(frame: Raw[Generator[PackageObject, None, PackageObject]]) -> None:
    raw_drop(frame, 0)
    raw_free(frame)


def frame_left(make: Raw[Callable[[int], Generator[PackageObject, None, PackageObject]]]) -> None:
    raw_drop(make, 0)
    raw_free(make)


def outside_frames(about: str, make: own[Callable[[int], Generator[PackageObject, None, PackageObject]]], waits: bool) -> PackageObject:
    held: Raw[Callable[[int], Generator[PackageObject, None, PackageObject]]] = raw_new(1)
    raw_put(held, 0, make)
    return package(py_frames(about, held, waits))
