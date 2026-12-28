import asyncio
from collections.abc import AsyncGenerator
from typing import NotRequired, TypedDict


class Row(TypedDict):
    n: int
    note: NotRequired[str]


async def notes(count: int) -> AsyncGenerator[str, None]:
    row: Row = {"n": 0, "note": "a first note that lives on the heap"}
    try:
        for i in range(count):
            if "note" in row:
                yield row["note"]
                await asyncio.sleep(0)
                yield row["note"] + "!"
                del row["note"]
            else:
                yield f"none {row}"
                row["note"] = "made in round " + str(i)
            row["n"] += 1
    finally:
        await asyncio.sleep(0)
        print("closed", row, row.get("note"))


async def read(count: int, most: int) -> None:
    made = notes(count)
    left = most
    async for text in made:
        print(text)
        left -= 1
        if left == 0:
            break
    await made.aclose()


async def run() -> None:
    for most in range(1, 7):
        print("most", most)
        await read(4, most)


def main() -> None:
    asyncio.run(run())


if __name__ == "__main__":
    main()
