import asyncio

import tinyaio

LOG: list[str] = []


async def _inner(n: int) -> int:
    global LOG
    LOG.append(f"in {n}")
    try:
        await asyncio.sleep(5)
    finally:
        LOG.append(f"out {n}")
    return n


async def outer(n: int) -> int:
    got: int = await tinyaio.back(_inner, n)
    return got


def log() -> list[str]:
    return LOG.copy()


def main() -> None:
    print("module")


if __name__ == "__main__":
    main()
