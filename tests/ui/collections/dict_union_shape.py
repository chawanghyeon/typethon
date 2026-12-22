from dataclasses import dataclass


@dataclass
class Item:
    size: int


def lists(rows: dict[str, list[int]], more: dict[str, list[int]]) -> None:
    both = rows | more
    print(both)


def left_held(rows: dict[str, list[int]]) -> None:
    both = rows | {"a": [1]}
    print(both)


def right_held(rows: dict[str, list[int]]) -> None:
    both = {"a": [1]} | rows
    print(both)


def merged_in_place(rows: dict[str, list[int]], more: dict[str, list[int]]) -> None:
    rows |= more
    print(rows)


def objects(items: dict[int, Item], more: dict[int, Item]) -> None:
    items |= more
    print(items)


def other_type() -> None:
    d = {"a": 1}
    print(d | {1: 1})
    print(d | [("a", 2)])


def other_operators() -> None:
    d = {"a": 1}
    e = {"b": 2}
    print(d + e)
    print(d & e)
    d += e
    d ^= e


def readonly(d: dict[str, int]) -> None:
    d |= {"b": 2}


def in_loop() -> None:
    d = {"a": 1}
    for k in d:
        d |= {k + "x": 1}


def main() -> None:
    lists({}, {})
    left_held({})
    right_held({})
    merged_in_place({}, {})
    objects({}, {})
    other_type()
    other_operators()
    readonly({})
    in_loop()


if __name__ == "__main__":
    main()
