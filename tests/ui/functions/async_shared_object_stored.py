from typethon import inout
from typing import Self
import asyncio


class Client:
    def __init__(self, name: str) -> None:
        self.name: str = name
        self.lines: list[str] = []

    async def write_lines(self: inout[Self]) -> None:
        await asyncio.sleep(0)
        self.lines.append(self.name)


async def main() -> None:
    clients = {"a": Client("a")}
    task = asyncio.create_task(clients["a"].write_lines())
    await task


if __name__ == "__main__":
    asyncio.run(main())
