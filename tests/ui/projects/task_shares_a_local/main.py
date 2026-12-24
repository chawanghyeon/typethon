import asyncio

from worker import finish


async def main() -> None:
    tail = 1
    print(await finish(), tail)


if __name__ == "__main__":
    asyncio.run(main())
