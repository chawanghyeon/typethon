import asyncio


async def size(text: str) -> int:
    await asyncio.sleep(0)
    return len(text)


async def say(text: str) -> None:
    await asyncio.sleep(0)
    print("say", text)


async def work(key: str) -> int:
    global RUNS
    await asyncio.sleep(0)
    RUNS.pop(key)
    return len(key)


RUNS: dict[str, asyncio.Task[int]] = {}


async def changed_while_awaited() -> None:
    global RUNS
    for key in ("a", "bcd"):
        RUNS[key] = asyncio.create_task(work(key))
    print(await RUNS["bcd"], len(RUNS))


async def main() -> None:
    runs = [asyncio.create_task(size("x" * n)) for n in range(4)]
    print(await runs[2], await runs[-1], [run.done() for run in runs])
    total = 0
    for run in runs:
        total += await run
    print(total)
    by_name: dict[str, asyncio.Task[int]] = {}
    said: dict[str, asyncio.Task[None]] = {}
    for name in ("one", "three"):
        by_name[name] = asyncio.create_task(size(name))
        said[name] = asyncio.create_task(say(name))
    print(await by_name["three"])
    await said["one"]
    print(sorted(said), said["three"].done())
    try:
        await by_name["none"]
    except KeyError as e:
        print("no task", e)
    try:
        await runs[9]
    except IndexError as e:
        print(e)
    popped = by_name.pop("one")
    print(await popped, len(by_name))
    waiting = [asyncio.create_task(size("late"))]
    print(waiting[0].cancel())
    try:
        await waiting[0]
    except asyncio.CancelledError:
        print("cancelled", waiting[0].cancelled())
    await changed_while_awaited()


if __name__ == "__main__":
    asyncio.run(main())
