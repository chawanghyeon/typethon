import asyncio


async def show_all(words: list[str]) -> None:
    async def show() -> None:
        await asyncio.sleep(0)
        print(words)

    task = asyncio.create_task(show())
    await task


async def main() -> None:
    await show_all(["a", "b"])


if __name__ == "__main__":
    asyncio.run(main())
