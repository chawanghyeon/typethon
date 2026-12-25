import asyncio


async def read(n: int) -> bytes:
    await asyncio.sleep(0)
    return b"\x07\x08"[:n]


async def ahead() -> None:
    (v,) = await read(1)
    a, b = await read(2)
    print(v, a, b)


def first(data: bytes) -> bytes:
    return data[:1]


def main() -> None:
    data = b"\x05\x06"
    (v,) = data[:1]
    a, b = data
    print(v, a, b)
    x, y = "é1"
    print(x, y)
    asyncio.run(ahead())
    try:
        a, b = first(data)
    except ValueError as e:
        print(e)


if __name__ == "__main__":
    main()
