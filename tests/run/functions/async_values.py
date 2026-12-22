import asyncio
from dataclasses import dataclass


@dataclass
class Point:
    x: int
    y: int


async def label(name: str, n: int) -> str:
    await asyncio.sleep(0)
    return f"{name}-{n}"


async def squares(n: int) -> list[int]:
    await asyncio.sleep(0)
    return [i * i for i in range(n)]


async def point(x: int) -> Point:
    await asyncio.sleep(0)
    return Point(x, x + 1)


async def failing(n: int) -> int:
    await asyncio.sleep(0)
    raise ValueError(f"bad {n}")


async def owned(words: list[str]) -> int:
    await asyncio.sleep(0)
    return len(words)


async def main() -> None:
    names = await asyncio.gather(label("a", 1), label("b", 2), label("c", 3))
    print(names)
    lists = await asyncio.gather(squares(2), squares(3))
    print(lists)
    pt = await point(5)
    print(pt.x, pt.y)
    rows, n = await asyncio.gather(squares(2), label("p", 4))
    print(rows, n)
    task = asyncio.create_task(label("t", 9))
    print(await task)
    try:
        await asyncio.gather(failing(1), failing(2))
    except ValueError as e:
        print("failed", e)
    try:
        print(await asyncio.create_task(failing(2)))
    except ValueError as e:
        print("task failed", e)
    print(await owned(["a", "b"]))


if __name__ == "__main__":
    asyncio.run(main())
