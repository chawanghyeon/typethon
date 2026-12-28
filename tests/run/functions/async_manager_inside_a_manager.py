import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass


@dataclass
class Conn:
    name: str
    sent: list[int]


@asynccontextmanager
async def opened(conn: Conn) -> AsyncGenerator[Conn, None]:
    print("open", conn.name)
    yield conn
    print("close", conn.name)


@asynccontextmanager
async def counted(name: str) -> AsyncGenerator[int, None]:
    async with opened(Conn(name, [1, 2])) as c:
        yield len(c.sent)
    print("still", c.name, c.sent)


async def main() -> None:
    for name in ("a", "b"):
        async with counted(name) as n:
            print("inside", n)
    print("end")


if __name__ == "__main__":
    asyncio.run(main())
