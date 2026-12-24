import asyncio

KEPT: list[asyncio.Task[int]] = []


async def one() -> int:
    await asyncio.sleep(0)
    return 1


async def again() -> None:
    try:
        print(asyncio.run(one()))
    except RuntimeError as err:
        print(err)


async def keeps() -> None:
    global KEPT
    KEPT.append(asyncio.create_task(one()))
    await asyncio.sleep(0.01)


def main() -> None:
    asyncio.run(again())
    asyncio.run(keeps())
    print(KEPT[0].done(), KEPT[0].result())


if __name__ == "__main__":
    main()
