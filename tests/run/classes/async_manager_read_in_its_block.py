import asyncio
from typing import Self

from typethon import inout


class Pool:
    def __init__(self) -> None:
        self.failed: list[str] = []

    async def __aenter__(self) -> Self:
        await asyncio.sleep(0)
        return self

    async def __aexit__(self: inout[Self], kind: object, error: BaseException | None, trace: object) -> None:
        self.failed.append("x")


async def work() -> str:
    pool = Pool()
    async with pool:
        return f"{pool.failed}"


def main() -> None:
    print(asyncio.run(work()))


if __name__ == "__main__":
    main()
