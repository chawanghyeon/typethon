import asyncio
from collections.abc import AsyncGenerator, Generator
from contextlib import asynccontextmanager, contextmanager

COUNT = 0
LOG: list[str] = []


@asynccontextmanager
async def scope(n: int) -> AsyncGenerator[int]:
    global COUNT, LOG
    COUNT += n
    LOG.append("in")
    try:
        yield COUNT
    finally:
        COUNT -= n
        LOG.append("out")


@contextmanager
def plain(n: int) -> Generator[int]:
    global COUNT, LOG
    COUNT += n
    LOG.append("p")
    yield COUNT
    COUNT = 0


async def main() -> None:
    global LOG
    LOG.clear()
    async with scope(3) as n:
        print(n, COUNT)
    with plain(5) as k:
        print(k, COUNT)
    print(COUNT, LOG)


if __name__ == "__main__":
    asyncio.run(main())
