from typethon import own


def pick(t: bool, xs: own[list[int]]) -> list[int]:
    return xs if t else []


def main() -> None:
    d: dict[str, list[int]] = {}
    print(pick(False, [1]), pick(True, [1]))
    print([], {}, len([]))
    x = [1] if d else []
    print(x, [1] + [], [] == [2])
    pair: tuple[list[int], int] | None = None
    pair = ([], 3)
    print(pair)
    y = [[], [1], []]
    print(y, d.get("a", []))


if __name__ == "__main__":
    main()
