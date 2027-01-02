from collections.abc import AsyncIterator, Iterator

from typethon import inout

from _redirect import redirect_stderr, redirect_stdout

__all__ = ["aclosing", "asynccontextmanager", "closing", "contextmanager", "nullcontext", "redirect_stderr", "redirect_stdout", "suppress"]

__lacks__ = {
    "AbstractContextManager": "a class with `__enter__` and `__exit__` needs no base; take a manager as its own class",
    "AbstractAsyncContextManager": "a class with `__aenter__` and `__aexit__` needs no base; take a manager as its own class",
    "ContextDecorator": "write the `with` inside the function",
    "AsyncContextDecorator": "write the `async with` inside the function",
    "ExitStack": "nest the `with` blocks, or keep what is to be closed in a list and close it in `finally`",
    "AsyncExitStack": "nest the `async with` blocks, or keep what is to be closed in a list and close it in `finally`",
    "chdir": "use `os.chdir` and go back in a `finally`",
}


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


@asynccontextmanager
async def aclosing[T](thing: inout[T]) -> AsyncIterator[T]:
    try:
        yield thing
    finally:
        await thing.aclose()


@contextmanager
def suppress[E](*exceptions: type[E]) -> Iterator[None]:
    try:
        yield None
    except E:
        pass


@contextmanager
def suppress__0() -> Iterator[None]:
    yield None
