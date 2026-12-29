QUARTERS: tuple[str, ...] = ("Q1", "Q2", "Q3", "Q4")


def book(names: list[str]) -> None:
    names.append("x")


def main() -> None:
    names = []
    book(names)
    for upto in (1, 2):
        print(f"-- to {QUARTERS[upto - 1]}", len(names))


if __name__ == "__main__":
    main()
