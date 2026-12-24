from typing import NamedTuple


class Entry(NamedTuple):
    name: str
    size: int


class Row(NamedTuple):
    key: str
    cells: list[int]


def made(name: str) -> Entry:
    return Entry(name, 1)


def several_types(entry: Entry) -> None:
    print(entry._asdict())


def unknown_field(entry: Entry) -> None:
    print(entry._replace(title="b"))


def by_position(entry: Entry) -> None:
    print(entry._replace("b"))


def of_a_call() -> None:
    print(made("a")._replace(size=2))


def shared_list(row: Row) -> None:
    print(row._replace(key="b"))


def names_of_a_call() -> None:
    print(made("a")._fields)


def main() -> None:
    several_types(Entry("a", 1))
    unknown_field(Entry("a", 1))
    by_position(Entry("a", 1))
    of_a_call()
    shared_list(Row("a", [1]))
    names_of_a_call()


if __name__ == "__main__":
    main()
