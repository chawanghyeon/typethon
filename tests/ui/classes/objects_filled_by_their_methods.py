import asyncio
from collections import deque
from typing import Generic, TypeVar

from typethon import inout, own

T = TypeVar("T")


class Stack(Generic[T]):
    def __init__(self) -> None:
        self.items: list[T] = []

    def push(self: inout["Stack[T]"], item: own[T]) -> None:
        self.items.append(item)

    def size(self) -> int:
        return len(self.items)


class Job:
    def __init__(self, kind):
        self.kind = kind


class Line:
    def __init__(self):
        self.pending = deque()
        self.names = Stack()

    def push(self, job):
        self.names.push(job.kind)
        self.pending.append(job)

    def drain(self):
        while self.pending:
            job = self.pending.popleft()
            print(job.kind, self.names.size())


async def work(queue):
    total = 0
    while True:
        item = await queue.get()
        if item is None:
            return total
        total += item


async def main() -> None:
    line = Line()
    line.push(Job("a"))
    line.push(Job("b"))
    line.drain()
    queue = asyncio.Queue(maxsize=5)
    for i in range(3):
        queue.put_nowait(i)
    await queue.put(None)
    print(await work(queue))


if __name__ == "__main__":
    asyncio.run(main())
