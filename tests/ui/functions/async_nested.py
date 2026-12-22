import asyncio


async def main() -> None:
    words = ["a", "b"]

    async def show() -> None:
        await asyncio.sleep(0)
        print(words)

    task = asyncio.create_task(show())
    await task


if __name__ == "__main__":
    asyncio.run(main())
