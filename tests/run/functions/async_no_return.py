import asyncio
from typing import NoReturn


async def fail(message: str) -> NoReturn:
    await asyncio.sleep(0)
    raise ValueError(message)


async def load(n: int | None) -> int:
    if n is None:
        await fail("no number")
    return n + 1


async def limited(n: int) -> int:
    if n > 0:
        return n
    await asyncio.wait_for(fail("not above zero"), 1)


async def main() -> None:
    print(await load(1))
    print(await limited(2))
    try:
        print(await load(None))
    except ValueError as e:
        print("caught", e)
    try:
        print(await limited(0))
    except ValueError as e:
        print("caught", e)
    task = asyncio.create_task(fail("in a task"))
    try:
        await task
    except ValueError as e:
        print("caught", e)


if __name__ == "__main__":
    asyncio.run(main())
