import asyncio
from dataclasses import dataclass
from typing import Any, Literal, NotRequired, TypedDict

from typethon import inout


class Cell(TypedDict):
    value: int | str
    row: int


class Slot(TypedDict):
    note: str | None
    kept: NotRequired[str]


class Job(TypedDict):
    state: Literal["new", "run", "done"]
    raw: Any


@dataclass
class Holder:
    cell: Cell
    slot: Slot


def by_store(c: inout[Cell]) -> None:
    if isinstance(c["value"], int):
        for i in range(3):
            print(i, c["value"])
            c["value"] = "text" + str(i)
        print("after", c["value"])


def by_update(c: inout[Cell]) -> None:
    if isinstance(c["value"], int):
        for i in range(3):
            print(i, c["value"])
            c.update({"value": "updated" + str(i)})
        print("after", c["value"])


def by_pair(c: inout[Cell]) -> None:
    if isinstance(c["value"], int):
        for i in range(3):
            print(i, c["value"])
            c["value"], c["row"] = "pair" + str(i), i
        print("after", c["value"])


def below_a_field(h: inout[Holder]) -> None:
    if isinstance(h.cell["value"], int) and h.slot["note"] is not None:
        for i in range(3):
            print(i, h.cell["value"], h.slot["note"])
            h.cell["value"] = "held" + str(i)
            h.slot["note"] = None
        print("after", h.cell["value"], h.slot["note"])


def in_while(s: inout[Slot]) -> None:
    turns = 3
    if s["note"] is not None:
        while turns > 0:
            try:
                print(turns, s["note"])
                s["note"] = None
            finally:
                turns -= 1
        print("after", s["note"])


def with_deleted(s: inout[Slot]) -> None:
    if "kept" in s:
        for i in range(3):
            print(i, s.get("kept"))
            if "kept" in s:
                del s["kept"]
            else:
                s["kept"] = "again" + str(i)
        print("after", s)


def in_nested_loops(j: inout[Job]) -> None:
    if j["state"] == "new" and isinstance(j["raw"], int):
        for i in range(2):
            for k in range(2):
                print(i, k, j["state"], j["raw"])
                if k == 1:
                    j["state"] = "run"
                    j["raw"] = "now a text"
        print("after", j["state"], j["raw"])


async def across_await() -> None:
    c: Cell = {"value": 7, "row": 0}
    if isinstance(c["value"], int):
        for i in range(3):
            await asyncio.sleep(0)
            print(i, c["value"])
            c["value"] = "awaited" + str(i)


def main() -> None:
    for change in (by_store, by_update, by_pair):
        cell: Cell = {"value": 5, "row": 1}
        change(cell)
        change(cell)
        print(cell)
    holder = Holder({"value": 5, "row": 1}, {"note": "a note that is long enough for the heap"})
    below_a_field(holder)
    print(holder)
    slot: Slot = {"note": "a note that is long enough for the heap", "kept": "a text that is long enough for the heap"}
    in_while(slot)
    with_deleted(slot)
    job: Job = {"state": "new", "raw": 3}
    in_nested_loops(job)
    print(job)
    asyncio.run(across_await())


if __name__ == "__main__":
    main()
