import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from typethon import own


@asynccontextmanager
async def tagged(name: str) -> AsyncGenerator[str, None]:
    print("enter", name)
    await asyncio.sleep(0)
    try:
        yield name.upper()
    finally:
        await asyncio.sleep(0)
        print("exit", name)


@asynccontextmanager
async def listed(items: own[list[str]], suffix: str = "!") -> AsyncGenerator[list[str], None]:
    items.append(suffix)
    yield items
    print("listed", len(items))


@asynccontextmanager
async def shielded() -> AsyncGenerator[None, None]:
    try:
        yield
    except ValueError:
        print("swallowed")


@asynccontextmanager
async def plain() -> AsyncGenerator[None, None]:
    print("plain in")
    yield
    print("plain out")


async def use(name: str) -> int:
    async with tagged(name) as t:
        print("inside", t)
        if name == "early":
            return 1
    return 2


async def loop() -> None:
    for i in range(3):
        async with tagged("loop" + str(i)) as t:
            if i == 0:
                continue
            if i == 2:
                break
            print("body", t)
    print("loop done")


async def main() -> None:
    print(await use("a"))
    print(await use("early"))
    async with listed(["x"]) as xs:
        print(xs)
    async with listed(["y"], suffix="?") as ys:
        print(ys)
    async with shielded():
        raise ValueError("boom")
    print("after shielded")
    async with plain():
        print("middle")
    async with tagged("outer") as a, tagged("inner") as b:
        print(a, b)
    try:
        async with tagged("raises"):
            raise KeyError("k")
    except KeyError:
        print("key error")
    await loop()


if __name__ == "__main__":
    asyncio.run(main())
