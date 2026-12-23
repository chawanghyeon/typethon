import asyncio


async def stubborn(name: str) -> str:
    try:
        await asyncio.sleep(5)
    except asyncio.CancelledError:
        print(name, "ignores")
    return name


async def group() -> str:
    names = await asyncio.gather(stubborn("a"), stubborn("b"))
    return "+".join(names)


async def cleaning() -> None:
    try:
        async with asyncio.timeout(0.05):
            try:
                await asyncio.sleep(1)
            except asyncio.CancelledError:
                print("cleaning")
                await asyncio.sleep(1)
    except TimeoutError:
        print("timeout")


async def again() -> None:
    async with asyncio.timeout(0.01):
        try:
            await asyncio.sleep(1)
        except asyncio.CancelledError:
            try:
                async with asyncio.timeout(0.01):
                    await asyncio.sleep(1)
            except TimeoutError:
                print("inner timed out after the outer one")


async def main() -> None:
    grouped = asyncio.create_task(group())
    await asyncio.sleep(0)
    await asyncio.sleep(0)
    grouped.cancel()
    try:
        print(await grouped)
    except asyncio.CancelledError:
        print("group cancelled")
    try:
        async with asyncio.timeout(0.01):
            print(await group())
    except TimeoutError:
        print("group timed out")
    cleaned = asyncio.create_task(cleaning())
    await asyncio.sleep(0)
    cleaned.cancel()
    try:
        await cleaned
        print("finished")
    except asyncio.CancelledError:
        print("cancelled")
    await again()


if __name__ == "__main__":
    asyncio.run(main())
