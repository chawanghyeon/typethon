import asyncio


async def stops(text: str) -> None:
    await asyncio.sleep(0)
    raise asyncio.CancelledError(text)


async def waits() -> None:
    await asyncio.sleep(10)


async def work() -> None:
    a = asyncio.create_task(stops("a"))
    for _ in range(2):
        try:
            await a
        except asyncio.CancelledError as e:
            print(repr(e), e.args, a.cancelled())
    try:
        await asyncio.gather(stops("b"), waits())
    except asyncio.CancelledError as e:
        print("gather", repr(e))
    try:
        await asyncio.wait_for(stops("w"), 5)
    except asyncio.CancelledError as e:
        print("wait_for", repr(e))
    unread = asyncio.create_task(stops("unread"))
    await asyncio.sleep(0.01)
    print(unread.done(), unread.cancelled())
    try:
        async with asyncio.TaskGroup() as g:
            g.create_task(stops("child"))
        print("group done")
        async with asyncio.TaskGroup() as g:
            g.create_task(waits())
            raise asyncio.CancelledError("body")
    except asyncio.CancelledError as e:
        print("body", repr(e))
    c = asyncio.create_task(waits())
    await asyncio.sleep(0)
    c.cancel()
    try:
        await c
    except asyncio.CancelledError as e:
        print("cancel", repr(e))
    raise asyncio.CancelledError("last")


def main() -> None:
    try:
        asyncio.run(work())
    except asyncio.CancelledError as e:
        print("run", repr(e))


if __name__ == "__main__":
    main()
