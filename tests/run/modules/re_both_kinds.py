import re

PAIR = re.compile(r"(?P<key>\w+)=(?P<value>\w+)")


def second(m: re.Match[str]) -> str:
    found = m.group(2)
    return "-" if found is None else found


def marks(word: str, text: str) -> list[str]:
    out: list[str] = []
    m = PAIR.search(text)
    if m is not None:
        out.append(m.group("key").upper() + " " + second(m))
    m = re.search(rf"(\w)?{re.escape(word)}(!)?", text)
    if m is not None:
        before = m.group(1)
        out.append(("none" if before is None else before.upper()) + " " + second(m))
    return out


def either(pattern: str, text: str) -> str:
    m = PAIR.fullmatch(text)
    if m is None:
        m = re.search(pattern, text)
    if m is None:
        return "no match"
    found = m.group(1)
    return "no group" if found is None else found


def written(template: str, text: str) -> str:
    return PAIR.sub(template, text)


def main() -> None:
    print(marks("c++", "size=12 ac++!"), marks("x", "x"))
    print(either(r"(\d+)?,", "a=b"), either(r"(\d+)?,", "a,"), either(r"(\d+)?,", "12,"), either("z(z)", "a"))
    for key, value in PAIR.findall("a=1 b=2"):
        print(key + value, re.findall(rf"{key}=(\d)", "a=1 b=2"), re.split(value, "0102"))
    print([piece.upper() for piece in re.split(r"([,;])", "a,b;c")])
    print(written(r"\2=\g<key>", "a=1 b=2"), PAIR.sub(r"\g<value>", "a=1 b=2"))
    try:
        print(either("(", "a"))
    except re.error as e:
        print("re.error", e)


if __name__ == "__main__":
    main()
