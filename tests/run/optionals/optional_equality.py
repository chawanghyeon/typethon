import re


def first(words: list[str], start: str) -> str | None:
    for w in words:
        if w.startswith(start):
            return w
    return None


def count(words: list[str]) -> int | None:
    return len(words) if words else None


def main() -> None:
    words = ["ab", "cd"]
    print(first(words, "a") == "ab", "ab" == first(words, "a"), first(words, "x") == "ab")
    print(first(words, "x") != "ab", "ab" != first(words, "a"))
    print(count(words) == 2, 2 == count(words), count([]) == 0, count([]) != 0)
    print(first(words, "x") == first(words, "y"), first(words, "a") == first(words, "c"))
    m = re.match(r"(a)|(b)", "b")
    if m is not None:
        print(m.group(1) == "a", m.group(2) == "b", "b" == m[2])


if __name__ == "__main__":
    main()
