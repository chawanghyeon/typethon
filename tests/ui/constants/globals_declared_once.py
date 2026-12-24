LOG: list[str] = []
TABLE: dict[str, int] = {}
SEEN: list[int] = []
COUNT = 0


def two(name: str) -> None:
    """Writes both."""
    LOG.append(name)
    TABLE[name] = 1


def beside_another(name: str) -> None:
    global COUNT
    COUNT += 1
    LOG.append(name)
    TABLE[name] = COUNT


def below_a_statement(name: str) -> None:
    size = len(name)
    global COUNT
    COUNT += size
    SEEN.append(size)


def read_above(n: int) -> None:
    size = len(SEEN)
    global COUNT
    COUNT += size
    SEEN.append(n)


def with_a_nested_function(n: int) -> None:
    def add(name: str) -> None:
        LOG.append(name)

    add("inner")
    SEEN.append(n)


def main() -> None:
    two("a")
    beside_another("b")
    below_a_statement("ccc")
    read_above(4)
    with_a_nested_function(5)
    print(LOG, TABLE, SEEN, COUNT)


if __name__ == "__main__":
    main()
