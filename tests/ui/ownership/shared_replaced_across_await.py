from typethon import inout
from typing import Self
import asyncio


class Inner:
    def __init__(self, n: int) -> None:
        self.names: list[str] = ["x" * n]

    async def show(self) -> int:
        await asyncio.sleep(0)
        return len(self.names[0])


class Outer:
    def __init__(self) -> None:
        self.inner: Inner = Inner(1)

    def renew(self: inout[Self]) -> None:
        self.inner = Inner(2)


outer = Outer()


async def main() -> None:
    global outer
    outer.renew()
    print(await outer.inner.show())


if __name__ == "__main__":
    asyncio.run(main())
