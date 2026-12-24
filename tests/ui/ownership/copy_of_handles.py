import asyncio
import copy
import sqlite3

from typethon import own


class Store:
    def __init__(self, conn: own[sqlite3.Connection]) -> None:
        self.conn: sqlite3.Connection = conn


def connections() -> None:
    conn = sqlite3.connect(":memory:")
    second = copy.deepcopy(conn)
    second.close()
    conn.close()


def held() -> None:
    store = Store(sqlite3.connect(":memory:"))
    copied = copy.deepcopy([store])
    print(len(copied))


def files() -> None:
    with open("data.txt") as f:
        again = copy.deepcopy(f)
        print(again.read())


async def waiting() -> None:
    lock = asyncio.Lock()
    queue: asyncio.Queue[int] = asyncio.Queue()
    other, line = copy.deepcopy(lock), copy.deepcopy(queue)
    print(other.locked(), line.qsize())


def main() -> None:
    connections()
    held()
    files()
    asyncio.run(waiting())


if __name__ == "__main__":
    main()
