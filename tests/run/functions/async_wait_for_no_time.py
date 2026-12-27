import asyncio

from typethon import own


async def say(name: str) -> None:
    for i in range(4):
        print(name, i)
        await asyncio.sleep(0)


async def count(names: own[list[str]]) -> int:
    print("never starts")
    await asyncio.sleep(0)
    return len(names)


async def stopped() -> None:
    try:
        await asyncio.wait_for(count(["x" * 40]), 0)
    except asyncio.CancelledError:
        print("cancelled while it gives up")
        raise


async def main() -> None:
    other = asyncio.create_task(say("other"))
    try:
        print(await asyncio.wait_for(count(["a" * 40, "b" * 40]), 0))
    except TimeoutError:
        print("no time")
    await other
    last = asyncio.create_task(say("last"))
    try:
        await asyncio.wait_for(asyncio.sleep(1), -1)
    except TimeoutError:
        print("no time to sleep")
    await last
    more = asyncio.create_task(say("more"))
    try:
        await asyncio.wait_for(asyncio.gather(count(["c" * 40]), count(["d" * 40])), 0)
    except TimeoutError:
        print("no time to gather")
    await more
    task = asyncio.create_task(stopped())
    await asyncio.sleep(0)
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        print("stopped")


if __name__ == "__main__":
    asyncio.run(main())
