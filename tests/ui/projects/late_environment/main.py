def limit() -> int:
    from config import LIMIT

    return LIMIT


def total() -> int:
    from counted import TOTAL

    return TOTAL


def main() -> None:
    print(limit(), total())


if __name__ == "__main__":
    main()
