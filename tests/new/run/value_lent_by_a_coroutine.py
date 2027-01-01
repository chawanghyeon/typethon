import asyncio

from typethon import borrow

items = {"a": [1]}


async def need(key: str) -> borrow[list[int]]:
    await asyncio.sleep(0)
    return items[key]


async def find(key: str) -> borrow[list[int] | None]:
    return items.get(key)


async def main() -> None:
    global items
    x = await need("a")
    x.append(4)
    print(len(x), x, len(await need("a")))
    y = await find("a")
    if y is not None:
        y.append(5)
    print(await find("b"), y, await find("a") or [3])
    print(items)
    await need("a")


if __name__ == "__main__":
    asyncio.run(main())
