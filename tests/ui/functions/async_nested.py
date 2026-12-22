import asyncio


async def main() -> None:
    async def inner() -> int:
        await asyncio.sleep(0)
        return 1

    print(await inner())


if __name__ == "__main__":
    asyncio.run(main())
