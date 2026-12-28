import asyncio


async def asks(limit: float | None) -> str:
    try:
        async with asyncio.timeout(limit):
            await asyncio.sleep(0.05)
    except TimeoutError:
        return "late"
    return "in time"


async def entered_twice() -> None:
    once = asyncio.timeout(5)
    async with once:
        print("entered")
    try:
        async with once:
            print("entered again")
    except RuntimeError as error:
        print(error, once.expired())


async def main() -> None:
    print(await asks(None), await asks(0.01), await asks(2.0))
    async with asyncio.timeout(5) as enough:
        await asyncio.sleep(0)
    print(enough.expired())
    async with asyncio.timeout(None) as endless:
        print(endless.expired())
    short = asyncio.timeout(0.02)
    print(short.expired())
    try:
        async with short:
            await asyncio.sleep(5)
    except TimeoutError:
        print("late", short.expired())
    async with asyncio.timeout(0.01) as caught:
        try:
            await asyncio.sleep(5)
        except asyncio.CancelledError:
            print("caught", caught.expired())
    print(caught.expired())
    whole = 3
    async with asyncio.timeout(whole):
        await asyncio.sleep(0)
    await entered_twice()


if __name__ == "__main__":
    asyncio.run(main())
