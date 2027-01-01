import asyncio


async def f(n: int) -> bool | None:
    print("f", n)
    return n > 0


async def g(n: int) -> int | str:
    print("g", n)
    return n


class Box:
    def __init__(self) -> None:
        self.n: int | None = 3


def made(n: int) -> Box:
    print("made", n)
    return Box()


class Guard:
    def __init__(self, waits: bool) -> None:
        self.waits: bool = waits

    async def __aenter__(self) -> None:
        pass

    async def __aexit__(self, kind: type[BaseException] | None, exc: BaseException | None, tb: object) -> bool | None:
        if self.waits:
            await asyncio.sleep(0)
        print("exit", self.waits, exc is None)
        return True


async def guarded() -> None:
    async with Guard(False):
        raise ValueError("a")
    async with Guard(True):
        raise ValueError("b")
    async with Guard(True):
        pass


async def run() -> None:
    await guarded()
    if await f(1):
        print("yes")
    if (await f(2)) is None:
        print("none")
    if isinstance(await g(3), str):
        print("str")
    while await f(0):
        pass
    print(bool(await f(4)), not await f(5), await f(6) or False)
    if made(1).n:
        print("n")
    if made(2).n is not None and made(3).n:
        print("nn")
    print((await g(7)) == 7, str(await g(8)))


if __name__ == "__main__":
    asyncio.run(run())
