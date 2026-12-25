import re


def rows(items: list[dict]) -> int:
    return len(items)


def made(n: int) -> list[dict]:
    out = []
    for i in range(n):
        out.append({"a": i, "b": "x"})
    return out


def patterns(words: list[str]) -> int:
    out = []
    for word in words:
        out.append({"word": word, "pattern": re.compile(word)})
    return len(out)


def gaps(n: int) -> int:
    out = []
    for i in range(n):
        out.append({"a": i, "b": None})
    return len(out)


def main() -> None:
    print(rows([{"a": 1, "b": "c"}]), made(2), gaps(2), patterns(["a"]))


if __name__ == "__main__":
    main()
