import asyncio


async def later(n: int) -> int:
    await asyncio.sleep(0)
    return n
