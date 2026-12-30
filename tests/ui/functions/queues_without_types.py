import asyncio


class Desk:
    def __init__(self, size):
        self.waiting = asyncio.Queue(maxsize=size)
        self.done = 0

    async def take(self):
        while (letter := await self.waiting.get()) is not None:
            self.done += len(letter)


async def feed(names, queue):
    for name in names:
        await queue.put((name, len(name)))
    await queue.put(None)


async def drain(queue):
    seen = []
    while True:
        item = await queue.get()
        if item is None:
            return seen
        name, size = item
        seen.append(name * size)


async def worker(name, numbers, done):
    while True:
        n = await numbers.get()
        done.put_nowait(f"{name}{n}")
        numbers.task_done()


async def main():
    queue = asyncio.Queue(maxsize=2)
    _, seen = await asyncio.gather(feed(["a", "bb"], queue), drain(queue))
    print(seen)
    numbers = asyncio.Queue()
    done = asyncio.Queue()
    for n in range(4):
        numbers.put_nowait(n)
    tasks = [asyncio.create_task(worker(f"w{i}", numbers, done)) for i in range(2)]
    await numbers.join()
    for t in tasks:
        t.cancel()
    print(len([done.get_nowait() for _ in range(done.qsize())]))
    desk = Desk(4)
    for letter in ["one", "three", None]:
        await desk.waiting.put(letter)
    await desk.take()
    print(desk.done)


if __name__ == "__main__":
    asyncio.run(main())
