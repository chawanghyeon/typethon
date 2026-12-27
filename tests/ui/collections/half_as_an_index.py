def median(values: list[int]) -> int:
    ordered = sorted(values)
    middle = len(ordered) / 2
    return ordered[middle]


def main() -> None:
    print(median([9, 1, 5]))


if __name__ == "__main__":
    main()
