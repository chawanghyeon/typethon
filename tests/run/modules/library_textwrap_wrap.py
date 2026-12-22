from textwrap import fill, indent, shorten, wrap

TEXTS = [
    "",
    "short",
    "The quick brown fox jumps over the lazy dog",
    "  leading and trailing   spaces   ",
    "tabs\tand\nnewlines\r\nand\x0bvertical\x0cforms",
    "a well-known state-of-the-art hyphenated--dash-ed example, e-mail me at foo-bar.com",
    "words--joined--by--dashes and -leading -- spaced --- dashes",
    "supercalifragilisticexpialidocious is long and so-is-this-hyphen-chain-xxxxxxxxxxxxxxxx",
    "x-1-2-3 a-b-c 1-2 ab-cd é-è-à ünï-cödé",
    "   ",
    "one two\n\nthree  four",
]


def main() -> None:
    for text in TEXTS:
        for width in (1, 7, 12, 20, 70):
            print(width, wrap(text, width))
    print(fill("The quick brown fox jumps over the lazy dog", 15))
    print(fill(TEXTS[2], width=20, initial_indent="> ", subsequent_indent="  "))
    print(wrap(TEXTS[7], 10, break_long_words=False))
    print(wrap(TEXTS[7], 10, initial_indent="ab", subsequent_indent="cd", break_long_words=False))
    print(wrap(TEXTS[2], 4, initial_indent="    "))
    try:
        wrap("x", 0)
    except ValueError as e:
        print(e)
    print(shorten("Hello  world!", width=12), shorten("Hello  world!", width=11), shorten("Hello world!", 5))
    print(shorten(TEXTS[2], 20), shorten(TEXTS[5], 30), shorten(TEXTS[2], 30, placeholder="..."), shorten("", 7))
    print(shorten("abc def", 7, placeholder="!"), shorten("supercalifragilistic word", 10, placeholder="[]"))
    try:
        shorten("a b c", 3, placeholder=" [...]")
    except ValueError as e:
        print(e)
    print(
        repr(indent("a\nb\n\n  \nc", "> ")), repr(indent("one\r\ntwo\rthree\x0bfour\nfive", "+")), repr(indent("", "x"))
    )
    print(repr(indent("x\u2028y\u2029 \n z", "-")), repr(indent("tail", "")), repr(indent("\n\n", "*")))


if __name__ == "__main__":
    main()
