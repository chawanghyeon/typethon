def shifted(numbers: list[int]) -> int:
    doubled = (n * 2 for n in numbers)
    moved = (n + 1 for n in doubled)
    return next(moved)


def main() -> None:
    print(shifted([1, 2]))


if __name__ == "__main__":
    main()
