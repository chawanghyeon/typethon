def sums(deltas: list[int]) -> list[int]:
    values = []
    for delta in deltas:
        values.append(delta + (values[-1] if values else 0))
    return values


def longest(words: list[str]) -> list[str]:
    best = []
    for w in words:
        best.append(w if not best or len(w) > len(best[-1]) else best[-1])
    return best


def levels(marks: list[tuple[str, float]]) -> dict[str, float]:
    held = {}
    for name, value in marks:
        held[name] = value + (held[name] if name in held else 0.5)
    return held


def main() -> None:
    print(sums([3, -1, 4]), sums([]))
    print(longest(["a", "ccc", "bb"]))
    print(levels([("a", 1.0), ("b", 2.0), ("a", 3.5)]))


if __name__ == "__main__":
    main()
