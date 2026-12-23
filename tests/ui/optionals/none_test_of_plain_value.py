def joined(first: str, second: str | None, third: str) -> str:
    assert first is not None
    if first is None or second is None or third is None:
        return "part"
    if third is None:
        return "none"
    size = len(first) if first is not None else 0
    if first is not None and (second == "x" or size > 1):
        return "some"
    return first + second


def main() -> None:
    print(joined("a", "b", "c"), joined("ab", "b", "c"), joined("a", None, "c"))


if __name__ == "__main__":
    main()
