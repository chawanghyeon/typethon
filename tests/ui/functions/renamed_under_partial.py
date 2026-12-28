from functools import partial


def total(start: int, list: list[int]) -> int:
    found = start
    for item in list:
        found += item
    return found


def main() -> None:
    of_two = partial(total, list=[1, 2])
    print(of_two(10))
    print(total(1, list=[5]))


if __name__ == "__main__":
    main()
