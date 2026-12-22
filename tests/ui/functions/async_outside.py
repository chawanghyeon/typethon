import asyncio


async def fetch(n: int) -> int:
    await asyncio.sleep(0)
    return n


def main() -> None:
    print(await fetch(1))


if __name__ == "__main__":
    main()
