from collections.abc import Iterator

from typethon import inout

from _redirect import redirect_stderr, redirect_stdout

__all__ = ["asynccontextmanager", "closing", "contextmanager", "nullcontext", "redirect_stderr", "redirect_stdout", "suppress"]


def asynccontextmanager() -> None:
    return None


def contextmanager() -> None:
    return None


@contextmanager
@lets_go
def nullcontext[T](enter_result: inout[T]) -> Iterator[T]:
    yield enter_result


@contextmanager
def nullcontext__0() -> Iterator[None]:
    yield None


@contextmanager
def closing[T](thing: inout[T]) -> Iterator[T]:
    try:
        yield thing
    finally:
        thing.close()


@contextmanager
def suppress[E](*exceptions: type[E]) -> Iterator[None]:
    try:
        yield None
    except E:
        pass


@contextmanager
def suppress__0() -> Iterator[None]:
    yield None
