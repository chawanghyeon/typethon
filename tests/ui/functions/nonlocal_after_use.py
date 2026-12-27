def count_even(values: list[int]) -> int:
    found = 0

    def note(value: int) -> None:
        if value % 2 == 0:
            print("even number", found + 1)
            nonlocal found
            found += 1

    for value in values:
        note(value)
    return found


def main() -> None:
    print(count_even([1, 2, 3, 4]))


if __name__ == "__main__":
    main()
