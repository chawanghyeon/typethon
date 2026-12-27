import asyncio
from collections.abc import AsyncGenerator, Generator
from contextlib import asynccontextmanager, contextmanager


@contextmanager
def lock(free: bool) -> Generator[str]:
    if not free:
        print("busy")
        return
    yield "held"
    print("released")


@contextmanager
def quiet(free: bool) -> Generator[None]:
    if free:
        yield


@asynccontextmanager
async def maybe(ready: bool) -> AsyncGenerator[str, None]:
    if ready:
        yield "ready"
    print("closing")


@asynccontextmanager
async def parsed(text: str) -> AsyncGenerator[int, None]:
    try:
        yield int(text)
    except ValueError as e:
        print("refused", e)


def enter(free: bool) -> None:
    try:
        with lock(free) as state:
            print(state)
        with quiet(not free):
            print("inside")
    except RuntimeError as e:
        print(type(e).__name__, e, e.__cause__)


async def use(ready: bool, text: str) -> None:
    try:
        async with maybe(ready) as state:
            print(state)
        async with parsed(text) as number:
            print(number)
    except RuntimeError as e:
        print("async", e)


async def visit() -> None:
    await use(True, "7")
    await use(True, "x")
    await use(False, "7")


def main() -> None:
    enter(True)
    enter(False)
    asyncio.run(visit())


if __name__ == "__main__":
    main()
