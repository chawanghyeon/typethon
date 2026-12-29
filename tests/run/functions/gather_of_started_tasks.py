import asyncio
from asyncio import create_task, gather


async def work(i: int, log: str) -> int:
    print(log, i, "starts")
    await asyncio.sleep(0)
    if i == 5:
        raise ValueError("five")
    print(log, i, "ends")
    return i * 2


async def main() -> None:
    print(await asyncio.gather(*[asyncio.create_task(work(i, "a")) for i in range(3)]))
    doubled = await gather(*[create_task(work(i, "b")) for i in (7, 8) if i != 7])
    print(sum(doubled))
    try:
        await asyncio.gather(*[asyncio.create_task(work(i, "c")) for i in (4, 5)])
    except ValueError as e:
        print(e)


if __name__ == "__main__":
    asyncio.run(main())
