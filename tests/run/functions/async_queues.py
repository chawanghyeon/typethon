import asyncio


class Job:
    def __init__(self, name: str, size: int) -> None:
        self.name: str = name
        self.size: int = size


async def producer(q: asyncio.Queue[str], count: int) -> None:
    for i in range(count):
        await q.put(f"item-{i}")
        print("put", i)
    await q.put("stop")


async def consumer(q: asyncio.Queue[str], name: str) -> None:
    while True:
        item = await q.get()
        print(name, "got", item)
        q.task_done()
        if item == "stop":
            break


async def main() -> None:
    q: asyncio.Queue[str] = asyncio.Queue(maxsize=2)
    await asyncio.gather(producer(q, 4), consumer(q, "c"))
    await q.join()
    print(q.qsize(), q.empty(), q.full(), q.maxsize)
    jobs: asyncio.Queue[Job] = asyncio.Queue()
    jobs.put_nowait(Job("a", 1))
    jobs.put_nowait(Job("b", 2))
    j = jobs.get_nowait()
    print(j.name, j.size, jobs.qsize())
    j2 = await jobs.get()
    print(j2.name, j2.size)
    try:
        jobs.get_nowait()
    except asyncio.QueueEmpty:
        print("empty")
    lists: asyncio.Queue[list[int]] = asyncio.Queue(1)
    lists.put_nowait([1, 2])
    print(lists.full())
    try:
        lists.put_nowait([3])
    except asyncio.QueueFull:
        print("full")
    print(lists.get_nowait())
    left: asyncio.Queue[str] = asyncio.Queue()
    left.put_nowait("left in the queue")
    nums: asyncio.Queue[int] = asyncio.Queue()
    waiting = asyncio.create_task(consumer_of(nums))
    await asyncio.sleep(0)
    nums.put_nowait(7)
    print(await waiting)
    try:
        nums.task_done()
        nums.task_done()
    except ValueError as e:
        print(e)


async def consumer_of(q: asyncio.Queue[int]) -> int:
    value = await q.get()
    print("consumer_of got", value)
    return value


if __name__ == "__main__":
    asyncio.run(main())
