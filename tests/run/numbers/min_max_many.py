from datetime import date


def shown(n: int) -> int:
    print("read", n)
    return n


def distance(a: str, b: str) -> int:
    row = list(range(len(b) + 1))
    for i, left in enumerate(a):
        diagonal = i
        row[0] = i + 1
        for j, right in enumerate(b):
            above = row[j + 1]
            changed = diagonal if left == right else diagonal + 1
            row[j + 1] = min(above + 1, row[j] + 1, changed)
            diagonal = above
    return row[len(b)]


def main() -> None:
    print(distance("kitten", "sitting"), distance("", "abc"))
    print(min(3, 1, 2), max(3, 1, 2, 9, 4), min(2.5, 0.5, 1.5), max("pear", "zoo", "fig"))
    print(max(date(2024, 1, 2), date(2025, 1, 1), date(2023, 5, 6)))
    print(min(shown(4), shown(2), shown(3)))
    nan = float("nan")
    print(min(nan, 1.0, 2.0), min(1.0, nan, 0.5), max(0.0, -0.0, 0.0), max(-0.0, 0.0, 0.0))
    words = ["b", "a", "c"]
    print(min(words[0], words[1], words[2]), words)


if __name__ == "__main__":
    main()
