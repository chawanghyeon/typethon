from functools import reduce


def added(a: int | None, b: int | None) -> int | None:
    return (a or 0) + (b or 0) + 100


def both(a: int | None, b: int | None) -> int | None:
    return None if a is None or b is None else a + b


def joined(a: str, b: str) -> str:
    return f"{a}{b}"


def main() -> None:
    missing_first: list[int | None] = [None, 5]
    missing_inside: list[int | None] = [1, None, 7, 8]
    print(reduce(added, missing_first), reduce(added, missing_inside), reduce(both, missing_inside))
    only: list[int | None] = [None]
    print(reduce(added, only))
    print(reduce(joined, ["x", "y", "z"]), reduce(joined, ["x"]))
    nothing: list[int | None] = []
    try:
        print(reduce(added, nothing))
    except TypeError as e:
        print("TypeError", e)


if __name__ == "__main__":
    main()
