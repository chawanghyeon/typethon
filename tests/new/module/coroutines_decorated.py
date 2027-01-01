import asyncio

import tinyaio

app = tinyaio.App("app")
LOG: list[str] = []


@app.tool()
async def add(a: int, b: int = 2) -> int:
    """Adds."""
    global LOG
    LOG.append(f"add {a} {b}")
    c: int = await tinyaio.double(a)
    return c + b


@app.tool(name="fails")
async def fail(text: str) -> str:
    await asyncio.sleep(0)
    raise ValueError(text)


@app.tool()
def plain(text: str) -> str:
    return text.upper()


async def _all() -> None:
    r: list[int] = await app.call_many("add", [1, 2, 3])
    print(r, LOG)
    try:
        await app.call("fails", "bad")
    except ValueError as e:
        print("caught", e)
    print((await app.call("plain", "x")).strip())


async def direct() -> int:
    n: int = await add(3, b=1)
    return n


def main() -> None:
    asyncio.run(_all())
    text: str = app.describe()
    print(text)
    asyncio.run(tinyaio.fails_not())
    n: int = asyncio.run(tinyaio.double(4))
    print(n)
    print(asyncio.run(direct()))
