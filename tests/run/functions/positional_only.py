from typethon import own


def clamp(value: int, low: int, high: int, /) -> int:
    return max(low, min(high, value))


def tag(name: str, /, mark: str = "-", *, sep: str = ":") -> str:
    return name + sep + mark


class Box:
    def __init__(self, items: own[list[str]]) -> None:
        self.items: list[str] = items

    def pick(self, i: int, /, default: str = "?") -> str:
        return self.items[i] if i < len(self.items) else default


def main() -> None:
    print(clamp(15, 0, 10), clamp(-3, 0, 10), clamp(5, 0, 10))
    print(tag("a"), tag("b", "!"), tag("c", mark="#", sep="="))
    box = Box(["x", "y"])
    print(box.pick(1), box.pick(5), box.pick(9, default="none"))


if __name__ == "__main__":
    main()
