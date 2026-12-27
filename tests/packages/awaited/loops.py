import asyncio
from collections.abc import AsyncIterator, Callable

LOG: list[str] = []
LOCK = asyncio.Lock()


class Box:
    def __init__(self, name: str) -> None:
        self.name: str = name

    async def told(self, n: int) -> str:
        await asyncio.sleep(0)
        return f"{self.name}{n}"


async def _locked(name: str) -> None:
    global LOG
    async with LOCK:
        LOG.append(f"in {name}")
        await asyncio.sleep(0.001)
        LOG.append(f"out {name}")


async def locked() -> list[str]:
    await asyncio.gather(_locked("a"), _locked("b"), _locked("c"))
    return LOG.copy()


async def _slow(n: float) -> float:
    try:
        await asyncio.sleep(n)
    finally:
        print("slow left", n)
    return n


async def limited() -> str:
    try:
        async with asyncio.timeout(0.01):
            await _slow(3.0)
    except TimeoutError:
        print("timeout")
    try:
        await asyncio.wait_for(_slow(4.0), 0.01)
    except TimeoutError:
        print("wait_for")
    return "done"


async def _bad(n: int) -> int:
    await asyncio.sleep(0.001 * n)
    raise KeyError(f"bad{n}")


async def grouped() -> int:
    total = 0
    async with asyncio.TaskGroup() as g:
        a = g.create_task(_slow(0.001))
        b = g.create_task(_slow(0.002))
    total += int((a.result() + b.result()) * 1000)
    try:
        async with asyncio.TaskGroup() as g:
            g.create_task(_bad(1))
            g.create_task(_slow(5.0))
    except* KeyError as e:
        print("group", e.exceptions)
    return total


async def _count(n: int) -> AsyncIterator[int]:
    try:
        for i in range(n):
            await asyncio.sleep(0)
            yield i
    finally:
        print("count left")


async def counted(n: int) -> list[int]:
    return [i async for i in _count(n)]


async def queued() -> list[int]:
    q: asyncio.Queue[int] = asyncio.Queue(2)
    got: list[int] = []

    async def put() -> None:
        for i in range(5):
            await q.put(i)

    t = asyncio.create_task(put())
    for _ in range(5):
        got.append(await q.get())
    await t
    return got


async def forgotten() -> None:
    asyncio.create_task(_bad(0))
    await asyncio.sleep(0.01)


async def left_behind() -> None:
    asyncio.create_task(_slow(9.0))
    await asyncio.sleep(0)


async def keeps(b: Box, names: list[str]) -> str:
    await asyncio.sleep(0.005)
    return b.name + "".join(names)


async def boxed(name: str) -> Box:
    await asyncio.sleep(0)
    return Box(name)


async def calls(f: Callable[[int], int]) -> int:
    await asyncio.sleep(0)
    return f(3)


def runs(n: float) -> float:
    return asyncio.run(_slow(n))
