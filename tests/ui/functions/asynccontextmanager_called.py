import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager


@asynccontextmanager
async def tagged(name: str) -> AsyncIterator[str]:
    yield name


async def main() -> None:
    t = tagged("a")
    print(t)


if __name__ == "__main__":
    asyncio.run(main())
