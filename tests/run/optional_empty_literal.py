def evens(xs: list[int]) -> list[int] | None:
    if not xs:
        return None
    return []


def main() -> None:
    counts: dict[str, int] | None = {}
    seen: set[int] | None = set()
    pair: tuple[list[int], int] | None = ([], 1)
    print(evens([]), evens([1]), counts, seen, pair)


if __name__ == "__main__":
    main()
