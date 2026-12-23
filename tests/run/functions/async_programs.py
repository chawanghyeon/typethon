import asyncio
from dataclasses import dataclass, field

LIMIT = 3
NAMES = ["a", "b", "c"]


class Problem(Exception):
    pass


@dataclass
class Job:
    name: str
    steps: list[str] = field(default_factory=list)


class Span:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def __enter__(self) -> None:
        print("enter", self.name)

    def __exit__(self, a: object, b: object, c: object) -> None:
        print("exit", self.name, a is None)


async def step(name: str, n: int) -> str:
    for i in range(n):
        print(name, i)
        await asyncio.sleep(0)
    return f"{name}{n}"


async def work(name: str, fails: bool) -> Job:
    job = Job(name)
    with Span(name):
        job.steps.append(await step(name, 2))
        if fails:
            raise Problem(name + " failed")
        job.steps.append(await step(name + "+", 1))
    return job


async def slow() -> int:
    await asyncio.sleep(0.02)
    print("never")
    return 1


async def guarded() -> str:
    try:
        n = await asyncio.wait_for(slow(), 0.001)
        return str(n)
    except TimeoutError:
        return "timed out"


async def forever() -> None:
    try:
        while True:
            await asyncio.sleep(0.001)
    except asyncio.CancelledError:
        print("cancelled")
        raise


async def lookup(d: dict[str, list[int]], key: str) -> int:
    total = 0
    for x in d[key]:
        await asyncio.sleep(0)
        total += x
    return total


async def main() -> None:
    first = await work("one", False)
    print(first, LIMIT, NAMES)
    try:
        await work("two", True)
    except Problem as e:
        print("problem", e)
    a, b = await asyncio.gather(step("x", 2), work("y", False))
    print(a, b)
    many = await asyncio.gather(step("p", 1), step("q", 2), step("r", 3))
    print(many)
    print(await guarded())
    t = asyncio.create_task(forever())
    await asyncio.sleep(0.003)
    t.cancel()
    try:
        await t
    except asyncio.CancelledError:
        print("saw cancel")
    print(t.done())
    print(await lookup({"k": [1, 2, 3]}, "k"))
    try:
        await asyncio.gather(work("g1", True), step("g2", 3))
    except Problem as e:
        print("gather", e)
    held = [await step(n, 1) for n in NAMES]
    print(held)
    print(f"{await step('f', 0)}!", (await step("z", 0)).upper())
    try:
        print(await lookup({"k": [1]}, "nope"))
    except KeyError as e:
        print("key", e)


if __name__ == "__main__":
    asyncio.run(main())
