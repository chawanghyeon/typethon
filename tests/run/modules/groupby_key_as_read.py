from itertools import groupby


def share(x: int) -> int:
    return 10 // x


def main() -> None:
    try:
        for key, group in groupby([5, 5, 2, 2, 0, 1], key=share):
            print(key, list(group))
    except ZeroDivisionError as e:
        print("ZeroDivisionError", e)
    for key, _group in groupby([5, 2, 0], key=share):
        print("first", key)
        break
    print([(key, list(group)) for key, group in groupby([1, 1, 4, 5, 1], key=share)])
    nothing: list[int] = []
    print([(key, list(group)) for key, group in groupby(nothing, key=share)])


if __name__ == "__main__":
    main()
