import asyncio

N: int = 1
TEXT: str = "a"
GIVEN: dict[str, int] = {}


def change() -> int:
    global N, TEXT
    N += 100
    TEXT = TEXT + "b"
    return 5


async def later() -> int:
    await asyncio.sleep(0)
    return change()


def boom(n: int) -> str:
    if n == 2:
        raise ValueError("two")
    return str(n)


async def one(n: int) -> int:
    await asyncio.sleep(0)
    return n


async def word(n: int) -> str:
    await asyncio.sleep(0)
    return "w" * n


async def main() -> None:
    print((N, await later()), N)
    first, second = await asyncio.gather(one(1), word(len(await asyncio.gather(one(1), one(2)))))
    print(first, second)
    task: asyncio.Task[int] = asyncio.create_task(one(3))
    print(await asyncio.gather(task, one(4)))


def texts() -> None:
    names = ["a"]
    try:
        names.extend(boom(i) for i in range(6))
    except ValueError:
        print(names)
    names.extend(str(len(names)) for _ in range(3))
    print(names)
    names.extend(name.upper() for name in names[:2])
    print(names)
    seen = {"q"}
    try:
        seen.update(boom(i) for i in range(6))
    except ValueError:
        print(sorted(seen))
    print(dict(x=1, y=2), dict(name="n", other="o"))


def letters() -> None:
    try:
        print(len(chr(0xD7FF)), len(chr(0x110000)))
    except ValueError as error:
        print(error)


if __name__ == "__main__":
    print((N, change()), N)
    print(TEXT < "ab", (TEXT, change()), TEXT + str(change()))
    print({TEXT: change()})
    asyncio.run(main())
    texts()
    letters()
