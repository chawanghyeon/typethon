def called(value) -> bool:
    return value.upper() == "A"


def looped(rows) -> int:
    count = 0
    for row in rows:
        count += 1
    return count


def computed(left, right=None) -> int:
    print(f"{left}")
    return left + 1


def packed(*parts, **named) -> int:
    return len(parts) + len(named)


def main() -> None:
    print(1)


if __name__ == "__main__":
    main()
