import asyncio


def _check(n: int) -> None:
    if n > 0:
        raise ValueError(f"while closing {n}")


async def bad_cleanup(n: int) -> int:
    try:
        await asyncio.sleep(0)
    finally:
        _check(n)
    return n


async def waits_again() -> None:
    try:
        await asyncio.sleep(0)
    finally:
        print("cleaning")
        await asyncio.sleep(0)
        print("cleaned")


def main() -> None:
    print("module")


if __name__ == "__main__":
    main()
