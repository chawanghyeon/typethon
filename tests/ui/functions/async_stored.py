import asyncio


async def fetch(n: int) -> int:
    await asyncio.sleep(0)
    return n


async def main() -> None:
    job = fetch(1)
    print(await job)


if __name__ == "__main__":
    asyncio.run(main())
