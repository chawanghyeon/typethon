from contextlib import nullcontext

from typethon import own


class Shelf:
    def __init__(self, items: own[list[str]]) -> None:
        self.items: list[str] = items

    @property
    def first(self) -> str:
        print("looked")
        return self.items[0]


def looked_up(table: dict[str, int], key: str) -> str:
    try:
        with nullcontext(table[key]):
            return "inside"
    except KeyError as e:
        return f"no {e}"


def picked(xs: list[int], at: int) -> str:
    try:
        with nullcontext(10 // xs[at]):
            return "inside"
    except (IndexError, ZeroDivisionError) as e:
        return str(e)


def first_of(shelf: Shelf) -> str:
    try:
        with nullcontext(shelf.first):
            return "inside"
    except IndexError as e:
        return str(e)


def main() -> None:
    print(looked_up({"a": 1}, "a"), looked_up({"a": 1}, "b"))
    print(picked([5, 0], 0), picked([5, 0], 1), picked([5, 0], 2), sep=" | ")
    print(first_of(Shelf(["x"])), first_of(Shelf([])), sep=" | ")
    names = ["n"]
    with nullcontext(names), nullcontext([]), nullcontext(None):
        names.append("m")
    print(names)


if __name__ == "__main__":
    main()
