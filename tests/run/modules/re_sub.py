import re

SWAP = re.compile(r"(\w+)@(\w+)")
NAMES = re.compile(r"(?P<first>\w+) (?P<last>\w+)")
NUMBER = re.compile(r"\d+")
TEMPLATE = r"\g<last>, \g<first>"


def double(m: re.Match[str]) -> str:
    return str(int(m.group()) * 2)


def brackets(m: re.Match[str]) -> str:
    return "[" + m.group() + "]"


def main() -> None:
    print(SWAP.sub(r"\2 at \1", "alice@home bob@work"))
    print(NAMES.sub(TEMPLATE, "Ada Lovelace and Alan Turing"))
    print(re.sub(r"(a)|b", r"[\1]", "abc"))
    print(re.sub(r"\d", r"\\", "a1b2"))
    print(re.sub(r"(\d)", r"\g<1>0", "a1b2"))
    print(re.sub(r"\s+", " ", "a   b \t c"))
    print(NUMBER.sub(double, "a1 b22 c333"))
    print(NUMBER.sub(lambda m: "<" + m.group() + ">", "7 and 8"))
    print(re.sub(r"\d+", brackets, "a1b22", count=1))
    print(re.sub(r"\d+", "#", "a1b22c333", count=2))
    print(NUMBER.sub("#", "a1b22", 0), NUMBER.sub("#", "a1b22", -1))
    print(re.subn(r"\d+", "#", "a1b22c333"))
    print(NUMBER.subn(double, "x5y6"))
    print(re.sub("é", "e", "café éclair"))
    print(re.sub(r"(?i)hello", "bye", "Hello HELLO"))
    print(re.sub(r"(?P<a>x)(y)?", r"\g<a>-\2-", "xy x"))
    print(re.escape("a.b*c?(d)[e]{f}|g^h$i\\j k-l#m&n~o\tp"))
    print(re.escape("日本語 ok_1"))
    print(re.sub(r"a\.b", "X", "a.b axb"))
    print(re.compile(r"(\d)(\d)").pattern, re.compile(r"(\d)(\d)").groups, re.compile("a", re.IGNORECASE).flags)


if __name__ == "__main__":
    main()
