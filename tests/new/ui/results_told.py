import asyncio
import tkinter
from contextlib import contextmanager


async def fetch(n: int):
    await asyncio.sleep(0)
    return [n]


async def fetch_all(count: int):
    out = []
    for i in range(count):
        out.append(await fetch(i))
    return out


def picked(n: int):
    yield n
    return "a"


@contextmanager
def seeded(n: int):
    print("in", n)
    yield
    print("out")


def nothing():
    yield


def padded(text: str, by: tuple[str, str] = ()) -> str:
    return by[0] + text


async def drained(queue: asyncio.Queue[int]) -> None:
    while (item := tkinter.loads("1")) is not None:
        print(item)


async def main():
    data: dict[str, int] = tkinter.loads("{}")
    print(data, asyncio)
    with seeded(3):
        print(await fetch_all(3), list(picked(2)))
    queue = asyncio.Queue()
    nothing()


if __name__ == "__main__":
    asyncio.run(main())
