import asyncio

BATCH = 100


async def work(n: int, steps: int) -> int:
    value = n
    for _ in range(steps):
        await asyncio.sleep(0)
        value = (value * 31 + n) % 1000003
    return value


async def run_tasks(n: int) -> int:
    total = 0
    for start in range(0, n, BATCH):
        end = min(start + BATCH, n)
        tasks = [asyncio.create_task(work(i, 3)) for i in range(start, end)]
        for task in tasks:
            value = await task
            total = (total * 31 + value) % 1000003
    return total


async def gather_all(n: int) -> int:
    total = 0
    for start in range(0, n, BATCH):
        end = min(start + BATCH, n)
        values = await asyncio.gather(*[work(i, 2) for i in range(start, end)])
        total += sum(values)
    return total


async def produce(queue: asyncio.Queue[int], n: int, seed: int) -> int:
    sent = 0
    for _ in range(n):
        seed = (seed * 1103515245 + 12345) % 2147483648
        item = seed % 1000
        sent += item
        await queue.put(item)
    await queue.put(-1)
    return sent


async def consume(queue: asyncio.Queue[int]) -> int:
    checksum = 0
    while True:
        item = await queue.get()
        if item < 0:
            return checksum
        checksum = (checksum * 31 + item) % 1000003


async def main() -> None:
    n_tasks = 3000
    total = await run_tasks(n_tasks)
    gathered = await gather_all(n_tasks)
    queue: asyncio.Queue[int] = asyncio.Queue(maxsize=16)
    producer = asyncio.create_task(produce(queue, n_tasks, 7))
    checksum = await consume(queue)
    sent = await producer
    print(total, gathered, checksum, sent)


if __name__ == "__main__":
    asyncio.run(main())
