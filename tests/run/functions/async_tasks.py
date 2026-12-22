import asyncio


async def step(name: str, rounds: int) -> int:
    for i in range(rounds):
        print(name, "step", i)
        await asyncio.sleep(0)
    return rounds


async def slow(name: str, seconds: float) -> str:
    await asyncio.sleep(seconds)
    print(name, "woke")
    return name


async def forever(name: str) -> None:
    while True:
        await asyncio.sleep(0.01)


async def quick() -> int:
    await asyncio.sleep(0.01)
    return 7


async def main() -> None:
    first = asyncio.create_task(step("a", 2))
    second = asyncio.create_task(step("b", 3))
    print("created")
    await asyncio.sleep(0)
    print("after one yield")
    print(await first, await second)
    results = await asyncio.gather(slow("x", 0.03), slow("y", 0.01), slow("z", 0.05))
    print(results)
    a, b = await asyncio.gather(step("c", 1), slow("d", 0.01))
    print(a, b)
    print(first.done(), second.done())
    print(await asyncio.wait_for(quick(), 1))
    try:
        await asyncio.wait_for(forever("f"), 0.05)
    except TimeoutError:
        print("timed out")
    t = asyncio.create_task(forever("g"))
    await asyncio.sleep(0.02)
    print(t.cancel())
    try:
        await t
    except asyncio.CancelledError:
        print("cancelled")


if __name__ == "__main__":
    asyncio.run(main())
