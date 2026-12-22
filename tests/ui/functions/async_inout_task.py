import asyncio

from typethon import inout


async def grow(xs: inout[list[int]]) -> None:
    await asyncio.sleep(0)
    xs.append(1)


async def main() -> None:
    nums = [1, 2, 3]
    await asyncio.gather(grow(nums), grow(nums))
    print(nums)


if __name__ == "__main__":
    asyncio.run(main())
