import re


def closed(letters: list[str]) -> int:
    total = 0
    for at, one in enumerate(letters):
        pattern = re.compile(re.escape(one), re.IGNORECASE)
        for other in {one.lower(), one.upper(), one.title(), one.swapcase(), one.casefold()}:
            if len(other) == 1 and pattern.fullmatch(other) is not None:
                total += (at + 1) * (ord(other) % 1009 + 1)
    return total


def main() -> None:
    letters = [chr(n) for n in range(1, 0x180) if not 0xD800 <= n < 0xE000]
    cased = [c for c in letters if c.lower() != c or c.upper() != c]
    print(len(cased), closed(cased))
    text = "".join(cased)
    print(len(re.findall(r"[a-z]", text, re.IGNORECASE)), len(re.findall(r"[α-ω]", text, re.I)))
    print(len(re.findall(r"[^k-s]", text, re.I)), len(re.findall(r"[^k-s]", text, re.I | re.A)))
    m = re.match(r"(?P<year>\d{4})-(?P<month>\d\d)(?P<rest>x)?", "2026-05")
    assert m is not None
    print(m.groupdict(), m.groupdict(""), m.expand(r"\g<month>/\1 \g<2>\n"), m.start("month"), m.span(2))
    print(m.re.pattern, m.string, m.pos, m.endpos, m.lastgroup, m.lastindex, m)
    print(re.escape("a.b*c [d]-é\n"), re.escape(b"a.b\xff"))


if __name__ == "__main__":
    main()
