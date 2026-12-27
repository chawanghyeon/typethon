import asyncio

GROWN: list[int] = [1, 2, 3]
SHRUNK: list[int] = [1, 2, 3, 4, 5]
PAIRS: list[tuple[int, int]] = [(1, 10), (2, 20)]


async def walk_grown() -> None:
    for x in reversed(GROWN):
        print("read", x)
        await asyncio.sleep(0)
    print("all read")


async def walk_shrunk() -> None:
    for x in reversed(SHRUNK):
        print("left", x)
        await asyncio.sleep(0)
    print("ended")


async def walk_pairs() -> None:
    for number, tenfold in reversed(PAIRS):
        await asyncio.sleep(0)
        print("pair", number, tenfold)


async def grow() -> None:
    global GROWN, PAIRS
    await asyncio.sleep(0)
    GROWN.append(4)
    PAIRS.append((3, 30))


async def shrink() -> None:
    global SHRUNK
    await asyncio.sleep(0)
    SHRUNK.clear()
    SHRUNK.append(9)


async def run() -> None:
    await asyncio.gather(walk_grown(), walk_pairs(), grow())
    await asyncio.gather(walk_shrunk(), shrink())
    print(GROWN, len(PAIRS), SHRUNK)
    empty: list[int] = []
    print([x for x in reversed(empty)], [x for x in reversed(GROWN) if x != 2])


def main() -> None:
    asyncio.run(run())


if __name__ == "__main__":
    main()
