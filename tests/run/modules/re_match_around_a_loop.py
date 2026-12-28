import re

WORD = re.compile(r"\s*([a-z]+|\d+)")
MARK = re.compile(r"\s*([!?])?")


def words(text: str) -> list[str]:
    out: list[str] = []
    m = WORD.match(text, 0)
    while m is not None:
        out.append(m.group(1))
        m = WORD.match(text, m.end())
    return out


def pairs(rows: list[str]) -> list[str]:
    out: list[str] = []
    for row in rows:
        m = WORD.match(row)
        while m:
            word: str = m[1]
            out.append(word)
            m = WORD.match(row, m.end())
    return out


def either(text: str) -> list[str | None]:
    out: list[str | None] = []
    m = WORD.match(text)
    for _ in range(3):
        if m is None:
            break
        out.append(m.group(1))
        m = MARK.match(text, m.end())
    return out


def main() -> None:
    print(words("ab 12  cd!ef"), words(""))
    print(pairs(["a b", "", "c 1 !"]))
    print(either("ab! cd"), either("ab cd"), either("!"))


if __name__ == "__main__":
    main()
