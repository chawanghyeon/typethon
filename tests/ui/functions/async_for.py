import asyncio


async def main() -> None:
    async for i in range(3):
        print(i)


if __name__ == "__main__":
    asyncio.run(main())
