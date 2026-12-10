from dataclasses import dataclass

from typethon import own


@dataclass
class Cell:
    value: int | str | list[int]
    note: str | None


def take(v: own[int | str | list[int]]) -> list[int]:
    if isinstance(v, list):
        return v
    return []


def total(cells: list[Cell]) -> int:
    n = 0
    for cell in cells:
        if isinstance(cell.value, int):
            n += cell.value
        elif isinstance(cell.value, str):
            n += len(cell.value)
        else:
            n += sum(cell.value)
    return n


def first_word(v: int | str) -> str:
    if isinstance(v, str):
        word = v
        return word
    return str(v)


def main() -> None:
    items = [1, 2, 3]
    held: int | str | list[int] = items
    print(take(held))
    other: int | str | list[int] = "text"
    print(take(other))
    other = [8]
    print(other)
    cells = [Cell(4, None), Cell("abc", "n"), Cell([5, 6], None)]
    print(total(cells), cells[1])
    cells[0].value = [7]
    cells[2].value = "xy"
    print(total(cells), cells)
    print(first_word("hello"), first_word(42))
    words: list[int | str] = ["a", 1, "b"]
    moved = words.pop()
    print(moved, words)
    try:
        key: int | str = "gone"
        raise KeyError(key)
    except KeyError as error:
        print("KeyError", error)


if __name__ == "__main__":
    main()
