import asyncio


def shown(group: ExceptionGroup) -> list[str]:
    return [f"{type(e).__name__}: {e}" for e in group.exceptions]


async def fail(n: int, after: float) -> int:
    await asyncio.sleep(after)
    raise ValueError(f"failed {n}")


async def slow(name: str) -> None:
    try:
        await asyncio.sleep(5)
        print(name, "never")
    except asyncio.CancelledError:
        print(name, "cancelled")
        raise


async def breaks() -> None:
    try:
        await asyncio.sleep(5)
    except asyncio.CancelledError:
        raise KeyError("late")  # noqa: B904


async def others_are_cancelled() -> None:
    try:
        async with asyncio.TaskGroup() as tg:
            tg.create_task(slow("a"))
            tg.create_task(fail(1, 0.01))
            print("body ends")
    except ExceptionGroup as e:
        print(e, shown(e))


async def body_is_cancelled() -> None:
    try:
        async with asyncio.TaskGroup() as tg:
            tg.create_task(fail(2, 0.01))
            await asyncio.sleep(5)
            print("never")
    except ExceptionGroup as e:
        print(shown(e))
    await asyncio.sleep(0)
    print("goes on")


async def several_fail() -> None:
    try:
        async with asyncio.TaskGroup() as tg:
            tg.create_task(fail(3, 0.0))
            tg.create_task(fail(4, 0.0))
            tg.create_task(breaks())
    except ExceptionGroup as e:
        print(e, shown(e))


async def body_raises() -> None:
    try:
        async with asyncio.TaskGroup() as tg:
            tg.create_task(slow("b"))
            tg.create_task(breaks())
            await asyncio.sleep(0)
            raise TypeError("body")
    except ExceptionGroup as e:
        print(shown(e))


async def waits() -> None:
    async with asyncio.TaskGroup() as tg:
        tg.create_task(slow("c"))


async def cancelled_from_outside() -> None:
    task = asyncio.create_task(waits())
    await asyncio.sleep(0.01)
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        print("outside", task.cancelled())


async def timed_out() -> None:
    try:
        async with asyncio.timeout(0.02):
            async with asyncio.TaskGroup() as tg:
                tg.create_task(slow("d"))
    except TimeoutError:
        print("timed out")


async def nested() -> None:
    try:
        async with asyncio.TaskGroup() as outer:
            outer.create_task(slow("e"))
            async with asyncio.TaskGroup() as inner:
                inner.create_task(fail(5, 0.01))
    except ExceptionGroup as e:
        print(shown(e))


async def main() -> None:
    await others_are_cancelled()
    await body_is_cancelled()
    await several_fail()
    await body_raises()
    await cancelled_from_outside()
    await timed_out()
    await nested()


if __name__ == "__main__":
    asyncio.run(main())
