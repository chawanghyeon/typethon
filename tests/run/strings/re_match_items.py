import re


def swapped(m: re.Match[str]) -> str:
    whole: str = m[0]
    return f"<{whole}|{m[1] or '-'}|{m['tail'] or '-'}>"


def upper(m: re.Match[str]) -> str:
    return m[0].upper()


def doubled(m: re.Match[bytes]) -> bytes:
    return m[0] + m[0]


def main() -> None:
    print(re.sub(r"(a)?b(?P<tail>c)?", swapped, "ab bc b abc"))
    print(re.sub(r"\w+", upper, "one two"))
    print(re.sub(rb"\d", doubled, b"a1b2"))
    m = re.search(input_pattern(), "xx-yy")
    if m is not None:
        print(m[0], m[0].count("x"), m[1])


def input_pattern() -> str:
    return "|".join(["(x+)-", "z"])


if __name__ == "__main__":
    main()
