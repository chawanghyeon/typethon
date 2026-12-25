from collections import Counter


def long_words(words: list[str]) -> list[str]:
    found = (w.upper() for w in words if len(w) > 3)
    out: list[str] = []
    for word in found:
        out.append(word)
    return out


def total(rows: list[list[int]]) -> int:
    cells = (cell * 2 for row in rows for cell in row)
    result = 0
    for cell in cells:
        result += cell
    return result


def first_even(numbers: list[int]) -> int:
    evens = (n for n in numbers if n % 2 == 0)
    return next(evens, -1)


def letters(words: list[str]) -> Counter[str]:
    counts: Counter[str] = Counter()
    counts.update(word[0] for word in words)
    counts.update(word[-1] for word in words if len(word) > 1)
    return counts


def main() -> None:
    words = ["tree", "ant", "table", "a"]
    print(long_words(words))
    print(total([[1, 2], [3]]))
    print(first_even([1, 3, 4, 6]), first_even([1]))
    counts = letters(words)
    print(counts["t"], counts["a"], counts["e"])


if __name__ == "__main__":
    main()
