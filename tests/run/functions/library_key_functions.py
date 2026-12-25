from itertools import groupby


def first(s: str) -> str:
    return s[0]


def main() -> None:
    words = sorted(["bb", "a", "cc", "ab"], key=len)
    for n, g in groupby(words, key=len):
        print(n, list(g))
    for c, g in groupby(sorted(words), key=first):
        print(c, list(g))
    for c, g in groupby(sorted(words), first):
        print(c, list(g))
    for c, g in groupby(words, key=str.upper):
        print(c, list(g))


if __name__ == "__main__":
    main()
