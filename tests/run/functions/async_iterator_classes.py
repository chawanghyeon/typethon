import asyncio
from typing import Self

from typethon import inout


class Countdown:
    def __init__(self, start: int) -> None:
        self.n: int = start

    def __aiter__(self) -> Self:
        return self

    async def __anext__(self: inout[Self]) -> int:
        await asyncio.sleep(0)
        if self.n == 0:
            raise StopAsyncIteration
        self.n -= 1
        return self.n + 1


class Lines:
    def __init__(self, text: str) -> None:
        self.parts: list[str] = text.split(",")
        self.at: int = 0

    def __aiter__(self) -> Self:
        return self

    async def __anext__(self: inout[Self]) -> str:
        if self.at >= len(self.parts):
            raise StopAsyncIteration
        self.at += 1
        return self.parts[self.at - 1].strip()


async def main() -> None:
    async for x in Countdown(3):
        print(x)
    async for line in Lines("a, b ,c"):
        print("[" + line + "]")
    c = Countdown(2)
    print(await anext(c))
    async for y in c:
        print("rest", y)
    try:
        await anext(c)
    except StopAsyncIteration:
        print("empty")
    left = 0
    async for z in Countdown(5):
        left = z
        if z == 3:
            break
    print("left at", left)


if __name__ == "__main__":
    asyncio.run(main())
