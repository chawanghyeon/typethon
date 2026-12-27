import asyncio


async def _spin(name: str) -> None:
    turns = 0
    while turns < 1000000:
        turns += 1
        await asyncio.sleep(0)
    print(name, "ended")


async def start(count: int) -> int:
    for i in range(count):
        asyncio.create_task(_spin(f"spin {i}"))
    await asyncio.sleep(0)
    return count


async def add(a: int, b: int) -> int:
    await asyncio.sleep(0)
    return a + b


def main() -> None:
    print("module")


if __name__ == "__main__":
    main()
