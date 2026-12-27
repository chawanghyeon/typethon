def middle(values: list[int]) -> int:
    ordered = [v for v in values]
    ordered = ordered.sort()
    return ordered[len(ordered) // 2]


def longer(values: list[int]) -> int:
    kept = [v for v in values]
    kept = kept.append(4)
    return len(kept)


def main() -> None:
    print(middle([5, 1, 4, 2, 3]))
    print(longer([1, 2]))


if __name__ == "__main__":
    main()
