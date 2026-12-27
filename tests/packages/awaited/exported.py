import asyncio

SEEN: list[str] = []


class Point:
    def __init__(self, x: int) -> None:
        self.x: int = x


async def _worker(name: str, n: int) -> int:
    global SEEN
    for i in range(n):
        SEEN.append(f"{name}{i}")
        await asyncio.sleep(0)
    return n * 10


async def add(a: int, b: int = 2) -> int:
    await asyncio.sleep(0.01)
    return a + b


async def both(names: list[str]) -> list[int]:
    return await asyncio.gather(*[_worker(name, i + 1) for i, name in enumerate(names)])


async def spawn(p: Point) -> str:
    t = asyncio.create_task(_worker("t", 3))
    await asyncio.sleep(0)
    got = await t
    return f"{p.x} {got}"


async def fails(text: str) -> None:
    await asyncio.sleep(0)
    raise ValueError(text)


async def waits(seconds: float) -> str:
    global SEEN
    try:
        await asyncio.sleep(seconds)
    except asyncio.CancelledError:
        SEEN.append("cancelled")
        raise
    finally:
        SEEN.append("left")
    return "slept"


def seen() -> list[str]:
    return SEEN.copy()
