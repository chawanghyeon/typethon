from collections.abc import Iterable


def longest(names: Iterable[str]) -> int:
    return max(len(name) for name in names)


def total(numbers: Iterable[int], start: int) -> int:
    return start + sum(numbers)


def main() -> None:
    words = ["one", "three"]
    print(longest(w.strip() for w in words))
    print(
        longest(
            w + "é"
            for w in words
            if w
        ),
        total((len(w) for w in words), 1),
    )
    print([0, *(len(w) for w in words)])


if __name__ == "__main__":
    main()
