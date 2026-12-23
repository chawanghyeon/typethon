import asyncio
from typing import Self

from typethon import inout, own


class Pool:
    def __init__(self, size: int) -> None:
        self.size: int = size
        self.used: list[str] = []

    async def __aenter__(self: inout[Self]) -> Self:
        await asyncio.sleep(0)
        self.used.append("open")
        print("opened", self.size)
        return self

    async def __aexit__(self: inout[Self], kind: object, error: object, trace: object) -> None:
        await asyncio.sleep(0)
        print("closed", self.used, kind is None)

    async def take(self: inout[Self], name: str) -> int:
        await asyncio.sleep(0)
        if len(self.used) > self.size:
            raise LookupError("empty")
        self.used.append(name)
        return len(self.used)


async def run(names: own[list[str]]) -> int:
    async with Pool(2) as pool:
        total = 0
        for name in names:
            total += await pool.take(name)
            if total > 100:
                return -1
        return total


async def main() -> None:
    print(await run(["a", "b"]))
    try:
        print(await run(["a", "b", "c", "d"]))
    except LookupError as e:
        print("lookup", e)
    async with Pool(1):
        print("inside")
    print(await asyncio.gather(run(["x"]), run(["y", "z"])))


if __name__ == "__main__":
    asyncio.run(main())
