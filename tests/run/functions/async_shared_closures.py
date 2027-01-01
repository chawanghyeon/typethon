import asyncio

from typethon import inout, own

RESULTS: list[int] = []
LOG: dict[int, str] = {}
LATE: list[str] = []
NUMS = [1, 2, 3]


async def collect() -> None:
    global RESULTS, LOG

    async def work(i: int) -> None:
        for _ in range(3 - i):
            await asyncio.sleep(0)
        RESULTS.append(i)
        LOG[i] = f"done {i}"

    await asyncio.gather(work(0), work(1), work(2))
    print(RESULTS, sorted(LOG.items()))


async def words() -> None:
    names = ["a", "b"]

    async def show(prefix: str, names: own[list[str]]) -> None:
        await asyncio.sleep(0)
        print(prefix, names)

    task = asyncio.create_task(show("one", names.copy()))
    names.append("c")
    await task


async def slow(out: inout[list[str]], done: asyncio.Event) -> None:
    await asyncio.sleep(0.01)
    out.append("late")
    print("slow saw", out)
    done.set()


async def launch(done: asyncio.Event) -> None:
    global LATE
    LATE.append("start")
    asyncio.create_task(slow(LATE, done))  # noqa: RUF006
    LATE.append("launched")
    print(LATE)


async def outlives() -> None:
    done = asyncio.Event()
    await launch(done)
    print("launch returned")
    await done.wait()
    print("finished")


async def inout_grow(xs: inout[list[int]]) -> None:
    await asyncio.sleep(0)
    xs.append(len(xs))


async def twice() -> None:
    global NUMS
    await asyncio.gather(inout_grow(NUMS), inout_grow(NUMS))
    print(NUMS)


async def main() -> None:
    await collect()
    await words()
    await outlives()
    await twice()


if __name__ == "__main__":
    asyncio.run(main())
