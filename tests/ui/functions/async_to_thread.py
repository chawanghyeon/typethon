import asyncio


def blocking(x: int) -> int:
    return x + 1


async def main() -> None:
    print(await asyncio.to_thread(blocking, 1))


if __name__ == "__main__":
    asyncio.run(main())
