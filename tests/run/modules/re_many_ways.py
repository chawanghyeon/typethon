import re

TEXT = "a" * 20 + "b" + "aaaa"
NESTED = re.compile(r"(a+)+$")
EMPTIES = re.compile(r"(a*)*$")
LAZY = re.compile(r"(a+?)+?(?:b$|aaa$)")
COUNTED = re.compile(r"(?:(a|aa)){3,30}$")
OPTIONAL = re.compile(r"(a?){12}a{20}b")
OR_EMPTY = re.compile(r"(?:a+)+c|b*")
BRANCHES = re.compile(r"(?:(a)|(aa))*(!)|(b)")
WORDS = re.compile(r"(\w+\s?)+;")
LINES = re.compile(r"^(a+)+$", re.MULTILINE)
CASES = re.compile(r"(?:(a)|(A))+$", re.IGNORECASE)
INSIDE = re.compile(r"((?:a{1,3}){1,9}?)+(c)?$")


def show(name: str, pattern: re.Pattern[str], text: str) -> None:
    print(name)
    for m in pattern.finditer(text):
        print([m.span(k) for k in range(pattern.groups + 1)], m.lastindex)


def main() -> None:
    show("nested", NESTED, TEXT)
    show("empties", EMPTIES, TEXT)
    show("lazy", LAZY, TEXT)
    show("counted", COUNTED, TEXT)
    show("optional", OPTIONAL, TEXT)
    show("or empty", OR_EMPTY, TEXT)
    show("branches", BRANCHES, TEXT)
    show("words", WORDS, "aaaa aaaa aaaa aaaa! aa bb; c;")
    show("lines", LINES, TEXT + "\naa\nab\naaa")
    show("cases", CASES, TEXT + "Aa")
    show("inside", INSIDE, "a" * 14 + "b" + "aaaa")
    print(re.sub(r"(a+)+c|b", "-", TEXT), re.split(r"(?:a+)+c|b", TEXT), re.findall(r"(a+)+c|(b)", TEXT))
    print(re.fullmatch(r"(a+)+", TEXT) is None, re.match(r"(a|a)*c", TEXT) is None)


if __name__ == "__main__":
    main()
