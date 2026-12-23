from typethon import inout, own


class Base:
    def __init__(self, items: own[list[str]]) -> None:
        self.items: list[str] = items


class Child(Base):
    def __init__(self, items: own[list[str]]) -> None:
        super().__init__(items)


def drain(base: inout[Base], n: int) -> None:
    base.items.clear()
    print(n)


def as_its_base() -> None:
    c = Child([str(12345)])
    drain(c, len(c.items[0]))
    print(c.items[0])


def bound_twice() -> None:
    rows = [[5], [0]]
    row = rows[0]
    print(row[0])
    row = rows[1]
    print(row.pop(row[0]))
    print(row[0])


def bound_in_branches(first: bool) -> None:
    rows = [[0], [0]]
    if first:
        row = rows[0]
    else:
        row = rows[1]
    print(row.pop(row[0]))
    print(row[0])


def main() -> None:
    try:
        as_its_base()
    except IndexError as e:
        print(e)
    try:
        bound_twice()
    except IndexError as e:
        print(e)
    try:
        bound_in_branches(False)
    except IndexError as e:
        print(e)


if __name__ == "__main__":
    main()
