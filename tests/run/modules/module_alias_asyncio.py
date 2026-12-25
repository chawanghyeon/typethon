import asyncio as aio


async def job() -> int:
    await aio.sleep(0)
    return 1


def main() -> None:
    print(aio.run(job()))


if __name__ == "__main__":
    main()
