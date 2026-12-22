import asyncio


class Box:
    async def __init__(self, n: int) -> None:
        self.n = n


async def main() -> None:
    await asyncio.sleep(0)


if __name__ == "__main__":
    asyncio.run(main())
