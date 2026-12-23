from typethon import borrow
class Scale:
    def __init__(self, by: int) -> None:
        self.by: int = by

    def times(self, n: int) -> int:
        return n * self.by


class Shelf:
    def __init__(self) -> None:
        self.scales: list[Scale] = [Scale(2)]

    @property
    def first(self) -> int:
        print("first")
        return 7

    def __getitem__(self, i: int) -> borrow[Scale]:
        print("item", i)
        return self.scales[i]


def made() -> Scale:
    print("made")
    return Scale(3)


def of_a_call(xs: list[int]) -> None:
    print(list(map(made().times, xs)))


def of_an_item(shelf: Shelf, xs: list[int]) -> None:
    print(list(map(shelf[0].times, xs)))


def property_for_each_key(shelf: Shelf, xs: list[int]) -> None:
    print(dict.fromkeys(xs, shelf.first))


def main() -> None:
    of_a_call([1, 2])
    of_an_item(Shelf(), [1, 2])
    property_for_each_key(Shelf(), [1, 2])
    print(list(map(",".join, [["a", "b"], ["c"]])))


if __name__ == "__main__":
    main()
