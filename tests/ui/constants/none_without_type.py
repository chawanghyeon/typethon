CURRENT = None
MIXED = None
NEVER = None


def choose(name: str) -> None:
    global CURRENT
    CURRENT = name


def first() -> None:
    global MIXED
    MIXED = 1


def second() -> None:
    global MIXED
    MIXED = "two"


def main() -> None:
    choose("a")
    print(CURRENT, NEVER)


if __name__ == "__main__":
    main()
