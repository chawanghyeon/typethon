import re


def read_text() -> None:
    pat = "a+"
    text = "aabbb-ab"

    def pick(wide: bool) -> None:
        nonlocal pat
        if wide:
            pat = "b+"

    print(re.findall(pat, text))
    pick(False)
    print(re.findall(pat, text))
    pick(True)
    print(pat, re.findall(pat, text))
    m = re.search(pat, text)
    if m is not None:
        print(m.span(), m.group())


def read_compiled() -> None:
    rule = re.compile("a")
    flags = re.IGNORECASE
    text = "aBcAb"

    def tighten() -> None:
        nonlocal rule, flags
        rule = re.compile("b")
        flags = re.MULTILINE

    print(rule.sub("-", text), re.findall("b", text, flags))
    tighten()
    print(rule.sub("-", text), rule.split(text), rule.pattern)
    print(re.findall("b", text, flags))


def read_constant(text: str) -> str:
    pat = "(a+)b"
    m = re.search(pat, text)
    return "" if m is None else m.group(1).upper()


def main() -> None:
    read_text()
    read_compiled()
    print(read_constant("aabbb-ab"))


if __name__ == "__main__":
    main()
