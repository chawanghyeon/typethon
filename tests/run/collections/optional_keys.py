def counts(words: list[str | None]) -> dict[str | None, int]:
    found: dict[str | None, int] = {}
    for word in words:
        found[word] = found.get(word, 0) + 1
    return found


def looked_up(table: dict[int | None, str], key: int | None) -> str:
    try:
        return table[key]
    except KeyError as e:
        return f"no {e}"


def main() -> None:
    words: list[str | None] = ["a", None, "long enough to be on the heap", None, "a"]
    found = counts(words)
    print(found, found[None], found["a"], None in found, "b" in found)
    for key, n in found.items():
        print("nothing" if key is None else key.upper(), n)
    del found[None]
    print(found, len(found))
    pairs: dict[tuple[str, str | None], int] = {("a", None): 1, ("a", "b"): 2}
    pairs[("a", None)] += 5
    print(pairs, ("a", "b") in pairs, ("b", None) in pairs)
    for (first, second), n in pairs.items():
        print(first, second, n)
    numbers: set[int | None] = {1, None, 2, None, 1}  # noqa: B033
    print(len(numbers), None in numbers, 1 in numbers, 3 in numbers)
    numbers.discard(None)
    print(sorted(n for n in numbers if n is not None), None in numbers)
    table: dict[int | None, str] = {None: "none", 0: "zero"}
    print(looked_up(table, None), looked_up(table, 0), looked_up(table, 7), looked_up({1: "one"}, None))
    listed: list[int | None] = [3, None, 4]
    print(None in listed, 4 in listed, 5 in listed)


if __name__ == "__main__":
    main()
