import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager


def mark(name: str, n: int) -> int:
    print("argument", name)
    return n


async def fetch(name: str, n: int) -> int:
    await asyncio.sleep(0)
    print("awaited", name)
    return n


@asynccontextmanager
async def span(start: int, stop: int, step: int = 1) -> AsyncGenerator[int, None]:
    print("enter", start, stop, step)
    yield stop - start
    print("leave")


async def main() -> None:
    async with span(stop=mark("stop", 9), start=mark("start", 2)) as size:
        print(size)
    async with span(1, step=await fetch("step", 3), stop=await fetch("stop", 5)) as size:
        print(size)


if __name__ == "__main__":
    asyncio.run(main())
