import re

HEADER = re.compile(rb"^(?P<name>[\w-]+):[ \t]*(?P<value>.*?)\r?$", re.MULTILINE)
WORD = re.compile(rb"\w+")
PREFIX = rb"id="
ID = re.compile(PREFIX + rb"(\d+)")
REQUEST = b"GET /a?id=12&id=7 HTTP/1.1\r\nHost: example.com\r\nX-Empty:\r\nAccept:  */*\r\n\r\n"


def shown(m: re.Match[bytes] | None) -> str:
    return "None" if m is None else f"{m.span()} {m.group()!r}"


def words(pattern: re.Pattern[bytes], data: bytes) -> list[bytes]:
    return pattern.findall(data)


def pieces(pattern: re.Pattern[bytes], data: bytes) -> list[bytes]:
    return pattern.split(data, 2)


def doubled(m: re.Match[bytes]) -> bytes:
    whole = m[0]
    return b"" if whole is None else whole + whole


def unquoted(m: re.Match[bytes]) -> bytes:
    code = m[1]
    return b"" if code is None else bytes([int(code, 16)])


def finding() -> None:
    print(re.findall(rb"\d+", REQUEST), ID.findall(REQUEST), WORD.findall(b"a \xe9t\xe9 b_1"))
    print(re.findall(rb"(\w)=(\w)?", b"a=1 b= c=3"))
    for name, value in HEADER.findall(REQUEST):
        print(name, value)
    for m in HEADER.finditer(REQUEST):
        print(m.start(), m.end("name"), m.group("name", "value"), m.lastgroup, m.lastindex)
    print(re.findall(rb"", b"ab"), re.findall(rb"x*", b"axb"), re.findall(rb"[^a-c]", b"abcd\x00\xff"))


def matching() -> None:
    m = re.match(rb"(\w+)\s+(\S+)(\s+HTTP/(\d)\.(\d))?", REQUEST)
    if m is not None:
        method, path, version, major, minor = m.groups()
        print(method, path, version, major, minor)
        print(m, m.span(2))
        print(m.group(1), m.group(1, 2), m.groups(b"-"))
    named = re.search(rb"(?P<key>[a-z]+)=(?P<value>\d+)", REQUEST)
    if named is not None:
        print(named["key"], named.group("value"), named.groupdict(), named.start("value"))
        print(int(named["value"]) + 1, named["key"].decode())
    print(shown(re.fullmatch(rb"[0-9a-f]{4}", b"00ff")), shown(re.fullmatch(rb"[0-9a-f]{4}", b"00fg")))
    print(shown(WORD.match(b"  ab")), shown(WORD.match(b"  ab", 2)), shown(WORD.search(b"  abc", 0, 4)))
    print(shown(re.search(rb"\xff+", b"a\xff\xffb")), shown(re.search(b"\x00", b"a\x00b")))


def classes() -> None:
    data = b"a1 _\xb2\xe9\xa0\x1c\t"
    print(re.findall(rb"\w", data), re.findall(rb"\W", data))
    print(re.findall(rb"\d", data), re.findall(rb"\s", data), len(re.findall(rb"\S", data)))
    print(re.findall(rb"\b\w", b"ab \xe9b c"), re.findall(rb"[\w\xe9]+", data))
    print(re.findall(rb"straSSe|\xc9", b"STRASSE strasse \xe9 \xc9", re.IGNORECASE))
    print(re.findall(rb"a.c", b"a\nc abc", re.DOTALL), re.findall(rb"(?x) a  b # both", b"ab"))
    print(re.findall(rb"(\w)\1", b"aabbcd"), re.findall(rb"(?<=:)\w+(?!\w|;)", b":ab :cd; :e"))


def splitting() -> None:
    print(re.split(rb"[,;]\s*", b"a, b;c,,d"), re.split(rb",", b"a,b,c", maxsplit=1))
    print(re.split(rb"(-)|(\+)", b"1-2+3"), re.split(rb"(\r?\n)", b"a\r\nb\nc"))
    print(re.split(rb"x*", b"axbc"))


def replacing() -> None:
    print(re.sub(rb"\s+", b" ", b"a  b\t\nc"), re.subn(rb"o", b"0", b"foo boo", count=3))
    print(re.sub(rb"(\w+)=(\w+)", rb"\2=\g<1>\n", b"a=1"), HEADER.sub(rb"\g<name>", b"A: 1\r\nB: 2"))
    print(re.sub(rb"(a)|b", rb"[\1]", b"ab"), re.sub(rb"x*", b"-", b"abxd"), re.sub(b"a", b"\\\\\xff", b"cat"))
    print(re.sub(rb"%([0-9A-F]{2})", unquoted, b"a%20b%C3%A9"), WORD.sub(doubled, b"ab c"))
    print(WORD.sub(lambda m: m.group().upper(), b"ab c"), re.subn(rb"z", doubled, b"ab"))


def objects() -> None:
    print(WORD.pattern, WORD.flags, WORD.groups, HEADER.flags, re.compile(rb"a", re.ASCII | re.IGNORECASE).flags)
    print(words(WORD, b"one two"), words(ID, REQUEST), pieces(re.compile(rb"\W"), b"a.b.c.d"))
    print(re.escape(b"a.b*c\n\x00\xff-"), re.escape("a.b"))


def errors() -> None:
    m = re.search(rb"(?P<a>x)", b"x")
    if m is not None:
        for name in ("a", "b"):
            try:
                print(m.group(name), m.start(name))
            except IndexError as e:
                print("IndexError", e)


def main() -> None:
    finding()
    matching()
    classes()
    splitting()
    replacing()
    objects()
    errors()


if __name__ == "__main__":
    main()
