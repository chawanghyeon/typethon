import asyncio


async def one() -> int:
    await asyncio.sleep(0)
    return 1


def total() -> int:
    return asyncio.run(one())

