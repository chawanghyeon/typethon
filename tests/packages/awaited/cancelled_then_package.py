import asyncio

import tinyaio


async def _long() -> None:
    await asyncio.sleep(5)


async def survives() -> int:
    t = asyncio.create_task(_long())
    try:
        await t
    except asyncio.CancelledError:
        print("stopped")
    n: int = await tinyaio.double(3)
    return n


async def survives_gather() -> int:
    try:
        await asyncio.gather(_long(), _long())
    except asyncio.CancelledError:
        print("stopped all")
    n: int = await tinyaio.double(4)
    return n


async def twice() -> str:
    t = asyncio.create_task(_long())
    try:
        await t
    except asyncio.CancelledError:
        print("once")
    try:
        await asyncio.sleep(5)
    except asyncio.CancelledError as e:
        return f"again {e.args}"
    return "slept"


def main() -> None:
    print("module")


if __name__ == "__main__":
    main()
