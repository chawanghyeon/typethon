import asyncio
from collections.abc import Callable
from typing import Self

from typethon import inout, own


class Database:
    def __init__(self, name: str) -> None:
        self.name: str = name
        self.rows: dict[int, str] = {}
        self.log: list[str] = []
        self.queries: int = 0

    async def insert(self: inout[Self], key: int, text: str) -> int:
        self.queries += 1
        await asyncio.sleep(0)
        self.rows[key] = text
        self.log.append(f"{self.name}:insert {key}")
        return len(self.rows)

    async def fetch(self: inout[Self], key: int) -> str | None:
        self.queries += 1
        await asyncio.sleep(0)
        return self.rows.get(key)

    async def replay(self) -> list[str]:
        seen: list[str] = []
        for line in self.log:
            await asyncio.sleep(0)
            seen.append(line.upper())
        return seen


class Service:
    def __init__(self, label: str) -> None:
        self.label: str = label
        self.db: Database = Database(label + "-db")
        self.names: list[str] = []

    async def add(self: inout[Self], name: str) -> str:
        count = await self.db.insert(len(self.names), name)
        self.names.append(name)
        await asyncio.sleep(0)
        return f"{self.label} {name} {count} {len(self.names)}"

    async def describe(self) -> str:
        parts: list[str] = []
        for name in self.names:
            await asyncio.sleep(0)
            parts.append(name)
        return self.label + ":" + ",".join(parts)


service = Service("main")
ACTIVE: list[str] = []


async def announce(names: list[str], what: str) -> int:
    total = 0
    for name in names:
        await asyncio.sleep(0)
        total += len(name) + len(what)
    return total


async def worker(prefix: str, count: int) -> None:
    global ACTIVE
    global service
    for i in range(count):
        ACTIVE.append(f"{prefix}{i}")
        print(await service.add(f"{prefix}{i}"))
        found = await service.db.fetch(i)
        if found is None:
            found = "nothing"
        print(prefix, i, found)


async def collect(names: own[list[str]]) -> None:
    global ACTIVE
    for name in names:
        await asyncio.sleep(0)
        ACTIVE.append(name + "!")


async def sized(size: Callable[[int], int]) -> int:
    await asyncio.sleep(0)
    return size(0)


async def main() -> None:
    first = asyncio.create_task(worker("a", 3))
    second = asyncio.create_task(worker("b", 2))
    print(await service.describe())
    await asyncio.gather(collect(["x", "y"]), collect(["z"]))
    await first
    await second
    print(await service.describe())
    print(await announce(ACTIVE, "seen"), ACTIVE)
    names = service.names
    print(await sized(lambda i: len(names[i])), len(names))
    print(await service.db.replay(), service.db.queries)


if __name__ == "__main__":
    asyncio.run(main())
