import asyncio


def blocking(x: int) -> int:
    return x + 1


async def main() -> None:
    loop = asyncio.get_running_loop()
    print(await loop.run_in_executor(None, blocking, 1))


if __name__ == "__main__":
    asyncio.run(main())
