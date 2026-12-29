def joined(groups: list[list[str]]) -> None:
    found = set()
    for group in groups:
        found.update(group)
    print(sorted(found))
    many = set()
    many.update([1, 2], [3])
    print(sorted(many))
    letters = set()
    letters.update("hello")
    print(sorted(letters))
    keys = set()
    for group in groups:
        keys.update(len(word) for word in group)
    keys.update({9, 8})
    print(sorted(keys))
    table = {"a": 1}
    names = set()
    names.update(table)
    names.update(table.keys())
    print(sorted(names))
    pairs = set()
    pairs.update((word, len(word)) for group in groups for word in group if word)
    print(sorted(pairs))


def main() -> None:
    joined([["a", "b"], ["b", "cc"]])


if __name__ == "__main__":
    main()
