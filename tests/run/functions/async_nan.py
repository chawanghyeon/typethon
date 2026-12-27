import asyncio
import sys

NAN = float("nan")


async def nap(seconds: float) -> str:
    try:
        await asyncio.sleep(seconds)
    except ValueError as e:
        return str(e)
    return "woke"


async def limited() -> str:
    try:
        async with asyncio.timeout(NAN):
            await asyncio.sleep(20)
    except TimeoutError:
        return "late"
    return "ran"


async def waited() -> str:
    try:
        return await asyncio.wait_for(nap(20.0), NAN)
    except TimeoutError:
        return "late"


async def unlimited() -> str:
    async with asyncio.timeout(None):
        return await nap(0.01)


async def main() -> None:
    print(await nap(NAN), await unlimited())
    if sys.version_info < (3, 13):
        print(await limited(), await waited())


if __name__ == "__main__":
    asyncio.run(main())
