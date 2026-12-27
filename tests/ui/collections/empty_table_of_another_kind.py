def first_repeat(words: list[str]) -> str:
    seen = {}
    for word in words:
        if word in seen:
            return word
        seen.add(word)
    return ""


def lengths(words: list[str]) -> int:
    found = []
    for word in words:
        found.add(len(word))
    return len(found)


def doubled(values: list[int]) -> int:
    kept = set()
    for value in values:
        kept.append(value * 2)
    return sum(kept)


def main() -> None:
    print(first_repeat(["a", "b", "a", "c"]))
    print(lengths(["a", "bb", "cc"]))
    print(doubled([1, 2, 2]))


if __name__ == "__main__":
    main()
