import asyncio


async def step(n: int, log: str) -> int:
    await asyncio.sleep(0.01 * n)
    if n == 1:
        raise ValueError(f"step {n}")
    print(log, n)
    return n


async def forever() -> None:
    try:
        await asyncio.sleep(60)
    finally:
        print("stopped")


async def closed() -> None:
    tasks = [asyncio.create_task(forever()) for _ in range(2)]
    await asyncio.sleep(0)
    for task in tasks:
        task.cancel()
    if tasks:
        await asyncio.gather(*tasks, return_exceptions=True)
    print([task.cancelled() for task in tasks])


async def waiting() -> None:
    try:
        await asyncio.gather(forever(), step(1, "beside"), return_exceptions=True)
    except asyncio.CancelledError:
        print("cancelled")
        raise


async def main() -> None:
    await closed()
    kept = [asyncio.create_task(step(n, "kept")) for n in (1, 2, 3)]
    await asyncio.gather(*kept, return_exceptions=True)
    print(kept[0].exception(), kept[2].result())
    await asyncio.gather(step(1, "one"), step(2, "two"), return_exceptions=True)
    await asyncio.gather(*[step(n, "listed") for n in (1, 2)], return_exceptions=True)
    none: list[asyncio.Task[int]] = []
    await asyncio.gather(*none, return_exceptions=True)
    outer = asyncio.create_task(waiting())
    await asyncio.sleep(0.05)
    outer.cancel()
    try:
        await outer
    except asyncio.CancelledError:
        print("outer", outer.cancelled())


if __name__ == "__main__":
    asyncio.run(main())
