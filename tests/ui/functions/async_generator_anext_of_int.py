import asyncio


async def main() -> None:
    n = 3
    print(await anext(n))


if __name__ == "__main__":
    asyncio.run(main())
