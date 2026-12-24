import asyncio

from typethon import inout


async def collect() -> None:
    results: list[int] = []
    log: dict[int, str] = {}

    async def work(i: int) -> None:
        for _ in range(3 - i):
            await asyncio.sleep(0)
        results.append(i)
        log[i] = f"done {i}"

    await asyncio.gather(work(0), work(1), work(2))
    print(results, sorted(log.items()))


async def words() -> None:
    names = ["a", "b"]

    async def show(prefix: str) -> None:
        await asyncio.sleep(0)
        print(prefix, names)

    task = asyncio.create_task(show("one"))
    names.append("c")
    await task


async def slow(out: inout[list[str]], done: asyncio.Event) -> None:
    await asyncio.sleep(0.01)
    out.append("late")
    print("slow saw", out)
    done.set()


async def launch(done: asyncio.Event) -> None:
    out: list[str] = ["start"]
    asyncio.create_task(slow(out, done))  # noqa: RUF006
    out.append("launched")
    print(out)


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
    nums = [1, 2, 3]
    await asyncio.gather(inout_grow(nums), inout_grow(nums))
    print(nums)


async def main() -> None:
    await collect()
    await words()
    await outlives()
    await twice()


if __name__ == "__main__":
    asyncio.run(main())
