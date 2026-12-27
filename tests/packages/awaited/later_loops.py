import asyncio

import tinyaio

app = tinyaio.App("app")
LOG: list[str] = []


@app.tool()
async def add(a: int, b: int = 2) -> int:
    global LOG
    LOG.append(f"add {a} {b}")
    await asyncio.sleep(0)
    return a + b


async def one() -> None:
    r: int = await app.call("add", 1)
    print(r)


async def two() -> None:
    r: int = await app.call("add", 1)
    print(r, LOG)


async def three() -> None:
    r: list[int] = await app.call_many("add", [1, 2])
    print(r)
