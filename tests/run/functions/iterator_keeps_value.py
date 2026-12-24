import asyncio
from collections.abc import Iterator


def words(count: int) -> list[str]:
    text = "a"

    def repeated() -> Iterator[str]:
        for _ in range(count):
            yield text

    found = list(repeated())
    text = "b"
    for part in repeated():
        found.append(part)
    text = "c"
    return [*found, text]


def rounds() -> None:
    for start in range(3):
        it = iter(lambda: start, 9)  # noqa: B023
        print(next(it), next(it))


async def waited() -> None:
    n = 1

    async def work() -> int:
        await asyncio.sleep(0)
        return n * 10

    first = await work()
    n = 2
    print(first, await work())


async def main() -> None:
    print(words(2))
    rounds()
    await waited()


if __name__ == "__main__":
    asyncio.run(main())
