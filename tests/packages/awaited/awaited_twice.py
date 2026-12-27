import asyncio


async def waits(n: int) -> int:
    await asyncio.sleep(0.005)
    print("slept", n)
    return n


def main() -> None:
    print("module")


if __name__ == "__main__":
    main()
