import asyncio
from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager


def f() -> Iterator[int]:
    yield 1
    raise StopIteration("x")


@contextmanager
def lent(name: str) -> Iterator[str]:
    try:
        yield name
    finally:
        print("end", name)


async def g() -> AsyncIterator[int]:
    yield 1
    raise StopAsyncIteration("y")


async def h() -> int:
    raise StopIteration("z")


async def main() -> None:
    try:
        async for n in g():
            print(n)
    except RuntimeError as e:
        print(e, repr(e.__cause__))
    try:
        print(await h())
    except RuntimeError as e:
        print(e, repr(e.__cause__))
    try:
        for n in f():
            print(n)
    except RuntimeError as e:
        print(e, repr(e.__context__), repr(e.__cause__), e.__suppress_context__)
    try:
        with lent("a"):
            raise StopIteration("out")
    except StopIteration as e:
        print("same", e)


if __name__ == "__main__":
    asyncio.run(main())
