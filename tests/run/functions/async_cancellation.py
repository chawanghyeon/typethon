import asyncio


class Guard:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def __enter__(self) -> None:
        print("+", self.name)

    def __exit__(self, kind: object, error: object, trace: object) -> None:
        print("-", self.name, kind is None)


async def leaf(name: str, seconds: float) -> str:
    with Guard(name):
        try:
            await asyncio.sleep(seconds)
        except asyncio.CancelledError:
            print(name, "stops")
            raise
    return name


async def stubborn(name: str) -> str:
    try:
        await asyncio.sleep(5.0)
    except asyncio.CancelledError:
        print(name, "ignores")
        await asyncio.sleep(0)
        return name + " anyway"
    return name


async def middle(name: str) -> str:
    return await leaf(name + ".leaf", 5.0) + "!"


async def holds(other: str) -> str:
    inner = asyncio.create_task(leaf(other, 5.0))
    await asyncio.sleep(0)
    try:
        return await inner
    except asyncio.CancelledError:
        print("holds sees", other)
        raise


async def both() -> str:
    a, b = await asyncio.gather(leaf("ga", 5.0), leaf("gb", 5.0))
    return a + b


async def limited(seconds: float) -> str:
    try:
        return await asyncio.wait_for(middle("lim"), seconds)
    except TimeoutError:
        return "timeout"


async def limited_group() -> str:
    try:
        return await asyncio.wait_for(both(), 0.001)
    except TimeoutError:
        return "group timeout"


async def after_cancel() -> None:
    await asyncio.sleep(0)
    print("ran on")


async def finishes(name: str, n: int) -> int:
    for _ in range(n):
        await asyncio.sleep(0)
    print(name, "finishes")
    return n


async def main() -> None:
    t = asyncio.create_task(middle("a"))
    await asyncio.sleep(0)
    print(t.cancel(), t.done())
    try:
        print(await t)
    except asyncio.CancelledError:
        print("a cancelled", t.done(), t.cancel())
    s = asyncio.create_task(stubborn("s"))
    await asyncio.sleep(0)
    s.cancel()
    print(await s)
    early = asyncio.create_task(leaf("early", 0.0))
    early.cancel()
    try:
        await early
    except asyncio.CancelledError:
        print("early never ran")
    h = asyncio.create_task(holds("inner"))
    await asyncio.sleep(0)
    await asyncio.sleep(0)
    h.cancel()
    try:
        await h
    except asyncio.CancelledError:
        print("h cancelled")
    g = asyncio.create_task(both())
    await asyncio.sleep(0)
    await asyncio.sleep(0)
    g.cancel()
    try:
        await g
    except asyncio.CancelledError:
        print("g cancelled")
    print(await limited(0.001))
    print(await limited_group())
    print(await asyncio.wait_for(stubborn("w"), 0.001))
    print(await asyncio.wait_for(leaf("quick", 0.0), 5.0))
    try:
        await asyncio.wait_for(asyncio.sleep(5.0), 0.001)
    except TimeoutError as e:
        print("slept too long", str(e) == "")
    first = asyncio.create_task(finishes("one", 3))
    second = asyncio.create_task(finishes("two", 1))
    print(await first + await second)
    left = asyncio.create_task(leaf("left", 5.0))
    await asyncio.sleep(0)
    print("main ends", left.done())


if __name__ == "__main__":
    asyncio.run(main())
