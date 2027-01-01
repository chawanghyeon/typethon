from dataclasses import dataclass

from typethon import inout

LOG: list[str] = []


@dataclass
class Box:
    rows: list[int]
    size: int


def noted(text: str) -> str:
    global LOG
    LOG.append(text)
    return text


def shown(rows: list[int]) -> dict[str, list[int]]:
    kept = [one + 1 for one in rows]
    return {"rows": kept, "size": [len(kept)], "last": [kept[-1]]}


def twice(rows: list[int]) -> list[list[int]]:
    kept = [one + 1 for one in rows]
    return [kept, (kept := [9]), [7]]


def parted(rows: list[int]) -> tuple[list[int], int, list[int]]:
    kept = [one + 1 for one in rows]
    first, size, other = kept, len(kept), [kept[0]]
    return first, size, other


def boxed(rows: list[int]) -> list[Box]:
    kept = Box([*rows], 0)
    return [kept, Box([*kept.rows, 1], kept.size + 1)]


def grow(rows: inout[list[int]]) -> int:
    rows.append(len(rows))
    return len(rows)


def main() -> None:
    print(shown([1, 2]), parted([3, 4]), boxed([5]), twice([6]))
    rows = [0]
    print(rows, grow(rows), rows, grow(rows))
    print(LOG, noted("a"), LOG, noted("b"))


if __name__ == "__main__":
    main()
