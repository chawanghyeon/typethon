import asyncio
from contextlib import asynccontextmanager


@asynccontextmanager
async def slot(gate, name, limit=3):
    await gate.acquire()
    print("in", name, limit)
    try:
        yield
    finally:
        gate.release()


async def main():
    gate = asyncio.Lock()
    async with slot(gate, "a"):
        print("body")
    async with slot(gate, "b", limit=1):
        print("again")


if __name__ == "__main__":
    asyncio.run(main())
