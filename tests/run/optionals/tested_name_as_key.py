class Pupil:
    def __init__(self, front: bool) -> None:
        self.front: bool = front


def broken(hall: list[list[str | None]], row: int, col: int, pupils: dict[str, Pupil]) -> bool:
    name = hall[row][col]
    return name is not None and pupils[name].front and row >= 0


class Item:
    def __init__(self, n: int, tag: str) -> None:
        self.n: int = n
        self.tag: str = tag


def pick(items: dict[str, Item], key: str | None, low: int) -> str:
    if key is not None and items[key].tag and items[key].n > low:
        return "yes"
    found = key is not None and items[key].n > low and items[key].tag == "t"
    return f"no {found} {key is not None and bool(items[key].tag) and low < 0}"


def label(items: dict[str, Item], key: str | None) -> str | bool:
    return key is not None and items[key].tag and items[key].tag + "!"


def main() -> None:
    print(broken([["a", None]], 0, 0, {"a": Pupil(True)}), broken([["a", None]], 0, 1, {"a": Pupil(True)}))
    items = {"x": Item(3, "t"), "y": Item(1, "")}
    print(pick(items, "x", 1), pick(items, "x", 9), pick(items, "y", 0), pick(items, None, 0))
    print(label(items, "x"), repr(label(items, "y")), label(items, None))


if __name__ == "__main__":
    main()
