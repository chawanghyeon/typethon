import asyncio
from collections.abc import Awaitable, Callable


def counter() -> Callable[[], Awaitable[int]]:
    seen: list[int] = []

    async def add() -> int:
        seen.append(1)
        await asyncio.sleep(0)
        return len(seen)

    return add


async def main() -> None:
    add = counter()
    print(await add())


if __name__ == "__main__":
    asyncio.run(main())
