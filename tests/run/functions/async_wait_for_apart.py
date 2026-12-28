import asyncio
from contextvars import ContextVar

USER: ContextVar[str] = ContextVar("user", default="nobody")


async def login(name: str) -> str:
    USER.set(name)
    await asyncio.sleep(0)
    return USER.get()


async def slow_login(name: str) -> str:
    USER.set(name + "x" * 40)
    await asyncio.sleep(5)
    return USER.get()


async def stubborn(name: str) -> str:
    try:
        await asyncio.sleep(5)
    except asyncio.CancelledError:
        print(name, "ignores the cancel")
    return name


async def waits() -> None:
    print("got", await asyncio.wait_for(stubborn("a" * 40), 5))
    print("goes on")


async def fails() -> None:
    await asyncio.sleep(0)
    raise ValueError("bad")


async def grouped() -> None:
    async with asyncio.TaskGroup() as group:
        group.create_task(fails())


async def around_a_group() -> None:
    for _ in range(2):
        try:
            await asyncio.wait_for(grouped(), 5)
        except ExceptionGroup as found:
            print(found, len(found.exceptions))
    try:
        await asyncio.wait_for(asyncio.sleep(5), 0.01)
    except TimeoutError:
        print("late")


async def main() -> None:
    print(await login("ann"), USER.get())
    print(await asyncio.wait_for(login("bob"), 5), USER.get())
    print(await asyncio.wait_for(asyncio.create_task(login("eve")), 5), USER.get())
    try:
        await asyncio.wait_for(slow_login("dan"), 0.01)
    except TimeoutError:
        print("late", len(USER.get()))
    print(await asyncio.wait_for(stubborn("late"), 0.01))
    task = asyncio.create_task(waits())
    for _ in range(4):
        await asyncio.sleep(0)
    task.cancel()
    try:
        await task
        print("finished")
    except asyncio.CancelledError:
        print("cancelled")
    print(task.cancelled())
    await around_a_group()


if __name__ == "__main__":
    asyncio.run(main())
