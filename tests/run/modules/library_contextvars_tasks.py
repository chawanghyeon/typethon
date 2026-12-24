import asyncio
from contextvars import ContextVar

REQUEST: ContextVar[str] = ContextVar("request", default="none")
STEPS: ContextVar[int] = ContextVar("steps", default=0)
REQUEST.set("module")


async def step(times: int) -> int:
    for _ in range(times):
        STEPS.set(STEPS.get() + 1)
        await asyncio.sleep(0)
    return STEPS.get()


async def handle(name: str, times: int) -> str:
    before = REQUEST.get()
    token = REQUEST.set(name)
    count = await step(times)
    inside = REQUEST.get()
    REQUEST.reset(token)
    return f"{before} {inside} {REQUEST.get()} {count}"


async def child() -> str:
    await asyncio.sleep(0)
    seen = REQUEST.get()
    REQUEST.set("changed by the child")
    return seen


async def forever() -> None:
    REQUEST.set("cancelled task")
    try:
        await asyncio.sleep(3600)
    finally:
        print("cleaned up", REQUEST.get())


async def main() -> None:
    print(REQUEST.get(), STEPS.get())
    print(await handle("awaited", 2), STEPS.get())
    for line in await asyncio.gather(handle("a", 3), handle("b", 1), handle("c", 2)):
        print(line)
    print(STEPS.get(), REQUEST.get())
    REQUEST.set("before the task")
    task = asyncio.create_task(child())
    REQUEST.set("after the task")
    print(await task)
    print(REQUEST.get())
    waiting = asyncio.create_task(forever())
    await asyncio.sleep(0)
    waiting.cancel()
    try:
        await waiting
    except asyncio.CancelledError:
        print("cancelled", REQUEST.get())


if __name__ == "__main__":
    asyncio.run(main())
