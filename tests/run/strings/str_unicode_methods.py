def shown(s: str) -> None:
    print(repr(s), repr(s.title()), repr(s.capitalize()), repr(s.swapcase()), repr(s.casefold()))
    print(repr(s.upper()), repr(s.lower()), s.islower(), s.isupper(), s.istitle())
    print(s.isidentifier(), s.isprintable(), s.isascii(), s.isalpha(), s.isspace())


def main() -> None:
    words = [
        "hello world",
        "HELLO WORLD",
        "Hello World",
        "hello-world 3rd it's O'NEIL",
        "straße",
        "ŉ ﬁ ﬂ ﬃ",
        "ǆungla ǅungla Ǆungla",
        "ΣΑΣ ΟΔΟΣ",
        "Σ",
        "aΣ",
        "AΣ.",
        "A'Σ",
        "ΑΣΑ",
        "İstanbul i̇",
        "ǰ ΐ ΰ",
        "ᾳ ᾼ ᾈ",
        "ʰellow ªb",
        "Ab1",
        "1a",
        "a1b",
        "x_y",
        "_x",
        "1x",
        "é",
        "é\u0301",
        "a\u0301b",
        "日本語",
        "",
        " ",
        "\t",
        "\x7f",
        "a\x00b",
        "\u00ad",
        "\u2028",
        "😀",
        "𐐨𐐀",
        "ß".upper(),
        "ǅ",
        "ᲀ",
        "ⅷ Ⅷ",
        "ⓐⒶ",
    ]
    for w in words:
        shown(w)
    print("a-b c_d e.f".title(), "ǆ".title(), "ΑΣ ΑΣ".title(), "ß".title(), "ﬁx".title(), "ŉ".title())
    print("ß".capitalize(), "ǆungla".capitalize(), "ΑΣ".capitalize(), "ΑΣ ΣΑ".capitalize(), "ŉ".capitalize())
    print("ß".swapcase(), "ΑΣ".swapcase(), "ΑΣΑ".swapcase(), "ǅ".swapcase(), "ﬁ".swapcase(), "ŉ".swapcase())
    print("ß".casefold(), "ΑΣ ς".casefold(), "ﬁ".casefold(), "İ".casefold(), "Ω".casefold(), "ẞ".casefold())


if __name__ == "__main__":
    main()
