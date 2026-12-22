import asyncio

from typethon import inout


async def grow(xs: inout[list[int]]) -> None:
    await asyncio.sleep(0)
    xs.append(1)


async def run(nums: list[int]) -> None:
    await asyncio.gather(grow(nums), grow(nums))
    print(nums)


async def main() -> None:
    await run([1, 2, 3])


if __name__ == "__main__":
    asyncio.run(main())
