def key_of(w: str) -> str:
    print("key", w)
    return w[0]


def value_of(w: str) -> int:
    print("value", w)
    return len(w)


def main() -> None:
    words = ["apple", "bob", "avocado", "cat"]
    lengths = {w: len(w) for w in words}
    print(lengths)
    firsts = {key_of(w): value_of(w) for w in words if w != "cat"}
    print(firsts)
    squares = {i: i * i for i in range(5) if i % 2 == 1}
    print(squares, len(squares))
    inverted = {v: k for k, v in lengths.items()}
    print(inverted)
    grid = {(r, c): r * 3 + c for r in range(2) for c in range(3)}
    print(grid[(1, 2)], len(grid))
    by_first: dict[str, list[str]] = {w[0]: [] for w in words}
    for w in words:
        by_first[w[0]].append(w)
    print(by_first)
    print(dict(zip(words, [0, 1, 2, 3], strict=False)), dict(lengths.items()) == lengths)


if __name__ == "__main__":
    main()
