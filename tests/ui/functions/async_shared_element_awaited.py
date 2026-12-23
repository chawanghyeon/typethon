from typethon import inout
import asyncio
from dataclasses import dataclass


@dataclass
class Row:
    name: str


async def tick(rows: inout[list[Row]], name: str) -> None:
    await asyncio.sleep(0)
    rows.append(Row(name))


async def main() -> None:
    rows: list[Row] = [Row("first")]
    task = asyncio.create_task(tick(rows, "second"))
    first = rows[0]
    await task
    print(first.name, len(rows))


if __name__ == "__main__":
    asyncio.run(main())
