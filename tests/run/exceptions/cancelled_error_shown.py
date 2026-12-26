import asyncio


async def waits() -> None:
    try:
        await asyncio.sleep(5)
    except BaseException as e:
        print(repr(e), type(e).__name__)
        raise


async def outer() -> None:
    task = asyncio.create_task(waits())
    await asyncio.sleep(0)
    task.cancel()
    try:
        await task
    except asyncio.CancelledError as e:
        print("got", repr(e))


def main() -> None:
    asyncio.run(outer())


if __name__ == "__main__":
    main()
