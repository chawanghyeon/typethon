import one
import two


class Item:
    pass


def main() -> None:
    print(one.names([one.Item(1), one.Last(2)]), two.labels([two.Item(1), two.Last(2)]))
    print(type(one.Box(1)).__name__, type(two.Box("a")).__name__, type(Item()).__name__)
    print(one.Box(1), two.Box("a"))
    print(type(one.Box(1)), type(two.Box("a")))
    held: list[one.Item] = [one.Last(1)]
    print(f"{type(held[0])} {type(held[0])!r}")


if __name__ == "__main__":
    main()
