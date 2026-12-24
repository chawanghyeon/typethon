import asyncio
from typing import NoReturn


async def stop(why: str) -> NoReturn:
    await asyncio.sleep(0)
    raise ValueError(why)


async def pick(k: int) -> str:
    x = "a" if k == 1 else await stop("no")
    return x + (("b" + str(k)) if k < 2 else await stop("big"))


async def tail(k: int) -> int:
    if k > 1:
        return await stop("tail")
    return k


async def main() -> None:
    print(await pick(1), await tail(1))
    try:
        print(await pick(3))
    except ValueError as e:
        print(e)
    try:
        print(await tail(3))
    except ValueError as e:
        print(e)


if __name__ == "__main__":
    asyncio.run(main())
