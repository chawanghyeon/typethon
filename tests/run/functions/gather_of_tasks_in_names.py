import asyncio

from typethon import own


async def work(n: int) -> int:
    await asyncio.sleep(0.001 * n)
    return n * 2


async def words(n: int) -> list[str]:
    await asyncio.sleep(0.001)
    return ["w"] * n


async def quiet(log: own[list[str]]) -> None:
    await asyncio.sleep(0.001)
    print(log)


async def name(n: int) -> str:
    return f"n{n}"


async def bad() -> int:
    await asyncio.sleep(0.001)
    raise ValueError("bad")


async def go() -> None:
    ann = asyncio.create_task(work(1))
    bob = asyncio.create_task(work(2))
    print(await asyncio.gather(ann, bob))
    print(ann.result(), await bob)
    a = asyncio.create_task(words(3))
    b = asyncio.create_task(name(4))
    x, y, z, w = await asyncio.gather(a, b, work(3), quiet(["q"]))
    print(x, y, z, w, a.done(), b.result())
    c = asyncio.create_task(quiet(["c"]))
    await asyncio.gather(c, asyncio.create_task(work(1)))
    await asyncio.gather(c, c)
    p, q = asyncio.create_task(bad()), asyncio.create_task(work(1))
    try:
        await asyncio.gather(p, q)
    except ValueError as e:
        print("caught", e, q.done())
    r = asyncio.create_task(bad())
    await asyncio.gather(q, r, return_exceptions=True)
    print(q.result(), r.exception())
    s, t = asyncio.create_task(work(1000)), asyncio.create_task(words(1))
    try:
        await asyncio.wait_for(asyncio.gather(s, t), 0.01)
    except TimeoutError:
        print("late", s.cancelled(), t.done())
    u, v = asyncio.create_task(words(1)), asyncio.create_task(words(2))
    print(await asyncio.gather(u, v))


def main() -> None:
    asyncio.run(go())


if __name__ == "__main__":
    main()
