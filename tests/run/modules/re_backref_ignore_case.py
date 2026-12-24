import re

QUOTED = re.compile(r"(['\"])(.*?)\1", re.IGNORECASE)
TWICE = re.compile(r"\b(\w+) \1\b", re.IGNORECASE)
PLAIN = re.compile(r"(\w)\1", re.IGNORECASE | re.ASCII)


def shown(pattern: str, text: str, flags: int) -> None:
    found = re.search(pattern, text, flags)
    print(None if found is None else found.group())


def main() -> None:
    print(QUOTED.findall("a 'b' \"C\""), QUOTED.sub("<\\2>", "say 'Hi' and \"no\""))
    print(TWICE.findall("The the ÉTÉ été Straße STRASSE ΣΑΣ σας İ i K k ß ẞ"))
    print(PLAIN.findall("aA Éé sſ zz"))  # noqa: RUF001
    print(re.findall(rb"(\w+)-\1", b"ab-AB x-y \xc9-\xe9", re.IGNORECASE))
    print(re.search(r"(?i:(a))\1", "Aa"), re.search(r"(a)(?i:\1)", "aA"))
    for text in ["abAB", "éÉ", "ab", "\u01c5\u01c6"]:
        shown(r"(..?)\1", text, re.IGNORECASE)
        shown(r"(..?)\1", text, re.IGNORECASE | re.ASCII)
        shown(r"(..?)\1", text, 0)


if __name__ == "__main__":
    main()
