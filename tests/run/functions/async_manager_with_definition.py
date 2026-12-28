import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager


@asynccontextmanager
async def logged(name: str) -> AsyncGenerator[int, None]:
    def shout(text: str) -> str:
        return text.upper() + "!"

    print(shout(name))
    await asyncio.sleep(0)
    yield len(name)
    print(shout("left " + name))


async def visit() -> None:
    def shout(count: int) -> str:
        return "#" * count

    async with logged("one") as a:
        async with logged("three") as b:
            print(a, b, shout(a))
    async with logged("again") as c:
        print(c, shout(c))


def main() -> None:
    asyncio.run(visit())


if __name__ == "__main__":
    main()
