import re

DATE = re.compile(r"(\d{4})-(\d{2})-(\d{2})")
PAIR = re.compile(r"(?P<key>\w+)=(?P<value>\w*)")
OPTIONAL = re.compile(r"(a)?(b)?c")
ALTERNATIVE = re.compile(r"(?:(x)|(y))+z")
CARET = re.compile(r"^b")
DOLLAR = re.compile(r"b$")


def show(m: re.Match[str] | None) -> None:
    if m is None:
        print("no match")
    else:
        print(m.group(), m.groups(), m.span(), m.lastindex)


def main() -> None:
    show(DATE.match("2024-05-17 and more"))
    show(DATE.match("x2024-05-17"))
    show(DATE.search("on 2024-05-17 and 1999-01-02"))
    show(DATE.fullmatch("2024-05-17"))
    show(DATE.fullmatch("2024-05-17!"))
    show(re.match(r"(\w+) (\w+)", "hello world again"))
    show(re.search(r"(\d+)(?:px|em)", "width: 120em;"))
    show(OPTIONAL.match("abc"))
    show(OPTIONAL.match("bc"))
    show(OPTIONAL.match("ac"))
    show(OPTIONAL.match("c"))
    show(ALTERNATIVE.match("xyxz"))
    show(ALTERNATIVE.match("yyz"))
    m = PAIR.search("  color=red;size=")
    if m is not None:
        print(m.group("key"), m.group("value"), m.start("value"), m.end("value"), m.span("key"))
        print(m.groupdict(), m.lastgroup)
    n = PAIR.search("size=; color=blue")
    if n is not None:
        print(n.groupdict(), n.group("value") == "", n[2])
    o = OPTIONAL.match("bc")
    if o is not None:
        print(o.group(1), o.group(2), o[0], o.groups("none"), o.start(1), o.end(1), o.span(1))
    text = "naïve café 日本語 über"
    for w in re.finditer(r"\w+", text):
        print(w.group(), w.start(), w.end(), len(w.group()))
    print(re.findall(r"[^\W\d_]+", text))
    accent = re.search("é", text)
    if accent is not None:
        print(accent.start(), accent.end())
    print(re.match(r"\s*$", "  \t\n") is not None, re.match(r"\S+$", "abc") is not None)
    print(DATE.match("2024-05-17 and more", 0, 8) is None, DATE.match("..2024-05-17", 2) is not None)
    print(CARET.search("ab", 1) is None, DOLLAR.search("abc", 0, 2) is not None)


if __name__ == "__main__":
    main()
