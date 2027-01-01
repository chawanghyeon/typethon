def merged(given: dict[str, int]) -> dict[str, int]:
    extra = {}
    return {**given, **extra}


def rows(names: list[str]) -> int:
    found = []
    for name in names:
        if name:
            found.append((name, len(name)))
        else:
            found.append((name, None))
    print(found)
    return len(found)


def main() -> None:
    print(merged({"a": 1}), rows(["a long name that stands on the heap", ""]))
    seen: dict[tuple[str, str | None], int] = {("a", None): 1}
    seen[("a", None)] += 2
    print(seen)
    sizes = [len(one) for one in ([] or ["a"])]
    print(sizes)


if __name__ == "__main__":
    main()
