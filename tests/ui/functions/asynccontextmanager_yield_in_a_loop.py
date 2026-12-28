import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager


@asynccontextmanager
async def slot(name: str) -> AsyncIterator[str]:
    for attempt in range(5):
        if attempt == 2:
            yield f"{name}@{attempt}"
            print("released", name)
            break
        await asyncio.sleep(0)


@asynccontextmanager
async def fallback(name: str) -> AsyncIterator[str]:
    try:
        print("connected", int(name))
    except ValueError as e:
        yield "backup, " + str(e)
        print("closed", name)


@asynccontextmanager
async def late(name: str) -> AsyncIterator[str]:
    try:
        print("connected", int(name))
    finally:
        yield name


async def main() -> None:
    async with slot("a") as t:
        print(t)
    async with fallback("x") as t:
        print(t)
    async with late("1") as t:
        print(t)


if __name__ == "__main__":
    asyncio.run(main())
