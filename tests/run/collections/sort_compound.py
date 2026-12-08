def main() -> None:
    pairs: list[tuple[int, str]] = [(3, "c"), (1, "b"), (3, "a"), (1, "a"), (2, "z")]
    pairs.sort()
    print(pairs)
    print(sorted(pairs, reverse=True))
    rows: list[list[int]] = [[2, 1], [1, 5, 0], [], [1, 5], [2]]
    rows.sort()
    print(rows)
    words: list[tuple[str, bool]] = [("b", True), ("a", True), ("b", False)]
    print(sorted(words))


if __name__ == "__main__":
    main()
