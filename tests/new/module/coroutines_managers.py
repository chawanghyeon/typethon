import asyncio

import tinyaio


async def _main() -> None:
    async with tinyaio.Client("a"):
        print("inside", tinyaio.told())
    print("after", tinyaio.told())
    try:
        async with tinyaio.opened("b"):
            raise ValueError("in b")
    except ValueError as e:
        print("caught", e, tinyaio.told())
    async with tinyaio.Client("quiet"):
        raise ValueError("hidden")
    print("went on", tinyaio.told())
    for i in range(3):
        async with tinyaio.opened(f"loop{i}"), tinyaio.Client("in"):
            if i == 1:
                continue
            await asyncio.sleep(0)
    print(tinyaio.told())
    print(await _returns(), tinyaio.told())
    t = asyncio.create_task(_waits())
    await asyncio.sleep(0.001)
    t.cancel()
    try:
        await t
    except asyncio.CancelledError:
        print("cancelled", tinyaio.told())


async def _returns() -> int:
    async with tinyaio.opened("r"):
        return 7


async def _waits() -> None:
    async with tinyaio.opened("w"):
        await asyncio.sleep(5)


async def not_manager() -> None:
    async with tinyaio.Later(3):
        print("no")


def main() -> None:
    asyncio.run(_main())
