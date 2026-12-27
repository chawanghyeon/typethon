from typing import NotRequired, TypedDict


class Options(TypedDict):
    name: str
    a: NotRequired[int]
    b: NotRequired[int]
    c: NotRequired[int]


def main() -> None:
    first: Options = {"name": "first"}
    second: Options = {"c": 3, "name": "second", "a": 1}
    first.update(second)
    print(first, list(first.keys()))
    third: Options = {"b": 9, "name": "third"}
    third.update(first)
    print(third, len(third))
    del third["b"]
    third["b"] = 7
    first.update(third)
    print(third, first)


if __name__ == "__main__":
    main()
