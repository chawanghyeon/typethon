import asyncio
from contextlib import aclosing


class Link:
    def __init__(self, name: str) -> None:
        self.name: str = name

    async def aclose(self) -> None:
        await asyncio.sleep(0)
        print("bye", self.name)


async def main() -> None:
    try:
        async with aclosing(Link("a")) as link:
            print(link.name)
            raise ValueError("x")
    except ValueError as error:
        print(error)


if __name__ == "__main__":
    asyncio.run(main())
