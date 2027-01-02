import re


def pairs(text: str) -> list[tuple[str, str]]:
    return re.findall(r"(\w+)=(\d*)", text)


def main() -> None:
    print(pairs("a=1 b= c=33"))
    found: list[tuple[bytes, bytes]] = re.compile(rb"(a)|(b)").findall(b"abba")
    print(found)
    anys: list[tuple[str, ...]] = re.findall(r"(a)(b)?(c)", "abcac")
    print(anys)
    m = re.match(r"(\d+)(?:-(\d+))?", "12")
    assert m is not None
    one: tuple[str, str | None] = m.groups()
    print(one)
    print(re.findall(r"a(b)", "abab"))
    parts: list[str | None] = re.split(r"(,)|(;)", "a,b;c")
    print(parts)
    print(re.compile(r"(?P<k>\w)=(?P<v>\w)?").sub(lambda m: f"{m['k']}:{m.group('v')}", "a=1 b= c=2"))


if __name__ == "__main__":
    main()
