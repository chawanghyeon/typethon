import asyncio


async def squares(n: int) -> list[int]:
    await asyncio.sleep(0)
    return [i * i for i in range(n)]


async def main() -> None:
    tasks = [asyncio.create_task(squares(n)) for n in [2, 3]]
    await asyncio.gather(*tasks)
    print("both ended")
    print(await asyncio.gather(*tasks))


if __name__ == "__main__":
    asyncio.run(main())
