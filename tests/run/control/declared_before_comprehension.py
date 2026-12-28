def largest(rows: list[int]) -> str:
    item: int
    doubled = [item * 2 for item in rows]
    item = doubled[-1]
    return f"{item} of {doubled}"


def joined(words: list[str]) -> str:
    text: str
    long = any(len(text) > 3 for text in words)
    if long:
        text = "long"
    else:
        text = "short"
    return text + " " + ",".join(text for text in words)


def counted(pairs: dict[str, int]) -> str | None:
    key: str | None
    n: int
    sizes = {key: n + 1 for key, n in pairs.items() if n}
    key = None
    n = len(sizes)
    return key if n else str(sizes)


def main() -> None:
    print(largest([1, 5, 3]))
    print(joined(["a", "bcde"]), joined(["a"]))
    print(counted({"a": 1}), counted({"b": 0}))


if __name__ == "__main__":
    main()
