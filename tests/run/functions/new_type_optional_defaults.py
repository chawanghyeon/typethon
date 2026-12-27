from typing import NewType

Id = NewType("Id", int)


def pick(a: Id = Id(3), b: Id | None = Id(4), c: Id | None = None) -> int:
    return a + (0 if b is None else b) + (0 if c is None else c)


class Box:
    limit: Id | None = Id(5)

    def get(self, n: Id | None = Id(6)) -> int:
        return 0 if n is None else n


def main() -> None:
    print(pick(), pick(Id(1), None, Id(2)), Box().get(), Box.limit)


if __name__ == "__main__":
    main()
