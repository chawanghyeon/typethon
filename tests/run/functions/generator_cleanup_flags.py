import asyncio
from collections.abc import AsyncIterator, Iterator


def parts(rows: list[str], limit: int) -> Iterator[str]:
    seen = 0
    kept = ""
    for row in rows:
        if len(row) > 2:
            kept = row + "!"
            seen += 1
        yield row
        if seen > limit:
            held = kept
            yield held
    yield kept


def walk(depth: int) -> Iterator[str]:
    name = f"level {depth}"
    if depth > 0:
        yield from walk(depth - 1)
    moved = [name] if depth % 2 == 0 else [name, name]
    yield name + str(len(moved))


async def ticks(count: int) -> AsyncIterator[str]:
    total = 0
    for i in range(count):
        text = f"tick {i}" if i % 2 else f"tock {i}"
        await asyncio.sleep(0)
        total += len(text)
        yield text
    yield str(total)


async def main() -> None:
    rows = ["a", "bcd", "ef", "ghij", "k"]
    print(list(parts(rows, 1)), list(parts([], 1)))
    first = parts(rows, 0)
    print(next(first), next(first), next(first))
    print(list(walk(5)))
    for name in walk(3):
        if name.startswith("level 2"):
            break
        print(name)
    print([text async for text in ticks(4)])
    async for text in ticks(9):
        if text == "tick 3":
            break


if __name__ == "__main__":
    asyncio.run(main())
