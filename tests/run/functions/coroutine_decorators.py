import asyncio
import functools
from collections.abc import Awaitable, Callable, Coroutine
from typing import Any, ParamSpec, TypeVar

P = ParamSpec("P")
T = TypeVar("T")


def logged(func: Callable[P, Awaitable[T]]) -> Callable[P, Awaitable[T]]:
    @functools.wraps(func)
    async def wrapper(*args: P.args, **kwargs: P.kwargs) -> T:
        print("start")
        result = await func(*args, **kwargs)
        print("end")
        return result

    return wrapper


def retried(times: int) -> Callable[[Callable[P, Coroutine[Any, Any, T]]], Callable[P, Coroutine[Any, Any, T]]]:
    def decorate(func: Callable[P, Coroutine[Any, Any, T]]) -> Callable[P, Coroutine[Any, Any, T]]:
        @functools.wraps(func)
        async def wrapper(*args: P.args, **kwargs: P.kwargs) -> T:
            for attempt in range(times):
                try:
                    return await func(*args, **kwargs)
                except ValueError as e:
                    print("again", attempt, e)
            raise RuntimeError("no more tries")

        return wrapper

    return decorate


@logged
async def add(a: int, b: int = 1) -> int:
    await asyncio.sleep(0)
    return a + b


@retried(2)
async def parse(text: str) -> list[int]:
    await asyncio.sleep(0)
    return [int(part) for part in text.split(",")]


async def main() -> None:
    print(await add(1, b=5))
    print(await parse("1,2"))
    try:
        await parse("x")
    except RuntimeError as e:
        print(e)


if __name__ == "__main__":
    asyncio.run(main())
