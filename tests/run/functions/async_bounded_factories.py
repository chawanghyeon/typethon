import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field


@dataclass
class Pool:
    name: str
    slots: asyncio.BoundedSemaphore = field(default_factory=asyncio.BoundedSemaphore)


def over(slots: asyncio.Semaphore) -> str:
    try:
        slots.release()
    except ValueError as error:
        return str(error)
    return "released"


def made(make: Callable[[int], asyncio.Semaphore]) -> asyncio.Semaphore:
    return make(2)


async def main() -> None:
    pool = Pool("p")
    async with pool.slots:
        print(pool.name, pool.slots.locked())
    print(over(pool.slots))
    print(over(made(asyncio.BoundedSemaphore)), over(made(asyncio.Semaphore)))
    print(over(asyncio.BoundedSemaphore(value=3)), over(asyncio.BoundedSemaphore()))


if __name__ == "__main__":
    asyncio.run(main())
