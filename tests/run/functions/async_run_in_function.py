import asyncio


async def fetch(n: int) -> int:
    await asyncio.sleep(0)
    return n


def run() -> int:
    return asyncio.run(fetch(1))


def main() -> None:
    print(run())


if __name__ == "__main__":
    main()
