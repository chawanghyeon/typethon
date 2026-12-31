def grouped(words: list[str]) -> dict[int, dict[str, int]]:
    groups = {}
    for word in words:
        inside = groups.setdefault(len(word), {})
        inside[word] = inside.get(word, 0) + 1
    return groups


def seen_once(words: list[str]) -> list[str]:
    seen = set()
    order = []

    def add(word: str) -> None:
        if word in seen:
            return
        seen.add(word)
        order.append(word)

    for word in words:
        add(word)
    print(sorted(seen))
    return order


def pairs() -> None:
    found, _ = "a", 1
    other, _ = 2.5, "b"
    print(found, other, callable(pairs), callable(other))


def lines() -> None:
    text = "a\x1cb\u2028c\x85d\r\ne\rf\n\n"
    print(text.splitlines(), text.splitlines(keepends=True))
    print(round(number=2.567, ndigits=1), pow(2, exp=5, mod=7), str(b"ab", encoding="ascii"))


def main() -> None:
    print(grouped(["a", "bc", "a", "de"]))
    print(seen_once(["b", "a", "b"]))
    pairs()
    lines()


if __name__ == "__main__":
    main()
