from dataclasses import dataclass

from typethon import inout, own


@dataclass
class Card:
    name: str
    marks: list[int]


@dataclass
class Box:
    held: Card


ROWS: list[Card] = [Card("first", [1]), Card("second", [2])]


def stored_and_new() -> None:
    shelf = [Card("a", [1]), Card("b", [2])]
    left = Card("new", [9])
    right = Card("x", [8])
    print(left, right)
    left = shelf[0]
    left, right = right, left
    print(left, right)
    print(shelf)


def stored_on_one_path(use_stored: bool) -> str:
    top = Card("made", [0])
    if use_stored:
        top = ROWS[-1]
    spare = Card("spare", [])
    if len(spare.marks) < len(top.marks):
        top, spare = spare, top
    return f"{top.name} {spare.name} {spare.marks}"


def read_by_another_name() -> None:
    first = Card("one", [1])
    second = Card("two", [2])
    kept = first
    first, second = second, first
    print(kept, first, second)


def turned(rounds: int) -> tuple[list[int], list[int]]:
    row = [-1]
    other = [-2]
    for i in range(rounds):
        row, other = other, row
        row.append(i)
    return row, other


def replaced(box: inout[Box], card: own[Card]) -> Card:
    card, box.held = box.held, card
    return card


def main() -> None:
    stored_and_new()
    print(stored_on_one_path(False), stored_on_one_path(True), stored_on_one_path(True))
    print(ROWS)
    read_by_another_name()
    print(turned(5), turned(0))
    box = Box(Card("old", [3]))
    print(replaced(box, Card("next", [4])))
    print(box)


if __name__ == "__main__":
    main()
