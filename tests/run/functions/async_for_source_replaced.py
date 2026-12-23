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


async def main() -> None:
    c = Countdown(3)
    async for n in c:
        print(n)
        if n == 2:
            c = Countdown(5)
            break
    async for n in c:
        print("next", n)


if __name__ == "__main__":
    asyncio.run(main())
