def option(text: str) -> tuple[str, str | None]:
    try:
        at = text.index("=")
    except ValueError:
        value = None
    else:
        text, value = text[:at], text[at + 1 :]
    return text, value


def halves(text: str) -> tuple[str, int]:
    return text[: len(text) // 2], len(text)


def last_even(xs: list[int]) -> int | None:
    found = None
    for x in xs:
        if x % 2 == 0:
            found, _ = x, 0
    return found


def last_of(words: list[str]) -> str:
    last = None
    for last in words:  # noqa: B007
        pass
    return "nothing" if last is None else last


def last_pair(pairs: list[tuple[str, int]]) -> str:
    count = None
    for name, count in pairs:
        if count > 1:
            break
        print(name, count)
    return f"{count}"


def nested(rows: list[tuple[int, str]]) -> str | None:
    first = None
    if rows:
        (number, first), size = rows[0], len(rows)
        print(number, size)
    return first


def head(words: list[str]) -> str | None:
    start = None
    if len(words) > 1:
        start, *rest = words
        print(rest)
    return start


def read_before(lines: list[str]) -> list[str]:
    out = []
    current = None
    for line in lines:
        if current is not None:
            out.append(f"{current}:{line}")
        current, size = halves(line)
        out.append(str(size))
    return out


def main() -> None:
    print(option("name=value"), option("flag"))
    print(last_even([1, 2, 4, 5]), last_even([1]))
    print(last_of(["a", "b"]), last_of([]))
    print(last_pair([("a", 1), ("b", 2), ("c", 3)]), last_pair([]))
    print(nested([(1, "x"), (2, "y")]), nested([]))
    print(head(["p", "q", "r"]), head(["p"]))
    print(read_before(["abcd", "ef"]))


if __name__ == "__main__":
    main()
