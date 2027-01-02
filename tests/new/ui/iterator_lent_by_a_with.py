import asyncio
from collections.abc import AsyncIterator
from contextlib import aclosing


async def numbers() -> AsyncIterator[int]:
    try:
        for n in range(5):
            await asyncio.sleep(0)
            yield n
    finally:
        print("closed")


class Link:
    def __init__(self, name: str) -> None:
        self.name: str = name

    async def aclose(self) -> None:
        await asyncio.sleep(0)
        print("bye", self.name)


async def main() -> None:
    async with aclosing(numbers()) as found:
        async for n in found:
            if n == 2:
                break
            print(n)
    print("after")
    try:
        async with aclosing(Link("a")) as link:
            print(link.name)
            raise ValueError("x")
    except ValueError as error:
        print(error)


if __name__ == "__main__":
    asyncio.run(main())
