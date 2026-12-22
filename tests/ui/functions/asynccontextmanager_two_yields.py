import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager


@asynccontextmanager
async def twice(name: str) -> AsyncIterator[str]:
    yield name
    yield name + "!"


async def main() -> None:
    async with twice("a") as t:
        print(t)


if __name__ == "__main__":
    asyncio.run(main())
