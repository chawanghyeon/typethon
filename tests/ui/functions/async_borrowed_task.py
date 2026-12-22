import asyncio


async def total(xs: list[int]) -> int:
    await asyncio.sleep(0)
    return sum(xs)


async def main() -> None:
    nums = [1, 2, 3]
    task = asyncio.create_task(total(nums))
    print(await task)


if __name__ == "__main__":
    asyncio.run(main())
