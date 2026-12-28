def shown(value) -> str:
    return f"[{value}]"


def joined(left, right: str) -> str:
    return f"{left}-{right}"


SHOWS = {"plain": shown}
PAIRS = [joined]


def main() -> None:
    print(SHOWS["plain"](3), shown(2.5))
    for pair in PAIRS:
        print(pair(1, "a"), pair(2, "b"))
    print(joined("x", "y"))


if __name__ == "__main__":
    main()
