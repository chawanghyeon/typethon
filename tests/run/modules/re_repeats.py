import re

NESTED = re.compile(r"(a+)+b")
LAZY = re.compile(r"<(.+?)>")
POSSESSIVE = re.compile(r"a*+a")
ATOMIC = re.compile(r"(?>a+)ab")
STAR = re.compile(r"(a*)*")
BOUNDED = re.compile(r"(?:ab){2,3}")
WORDS = re.compile(r"(\w)\1")
MIXED = re.compile(r"(?P<q>['\"]).*?(?P=q)")


def show(m: re.Match[str] | None) -> None:
    if m is None:
        print("no match")
    else:
        print(m.group(), m.groups(), m.span())


def main() -> None:
    show(NESTED.match("aaab"))
    show(NESTED.match("aaac"))
    show(LAZY.search("x <b>bold</b> y"))
    show(POSSESSIVE.match("aaa"))
    show(ATOMIC.match("aaab"))
    show(STAR.match("aaa"))
    show(STAR.match("baa"))
    show(BOUNDED.match("abababab"))
    show(BOUNDED.match("ab"))
    show(WORDS.search("hello"))
    show(MIXED.search("say 'hi' or \"bye\""))
    show(re.match(r"(a|ab)(c|bcd)(d*)", "abcd"))
    show(re.match(r"(?:(a)|b)*", "ab"))
    show(re.match(r"(?:(a)|(b))*", "ba"))
    show(re.search(r"a{2}?", "aaaa"))
    show(re.search(r"a{,2}", "aaaa"))
    show(re.search(r"(a)|b", "b"))
    show(re.search(r"(?<=\$)\d+(?!\d)", "cost $42 and 7"))
    show(re.search(r"(?<!a)b", "abb"))
    show(re.match(r"(?=(\d+))\w+", "123abc"))
    show(re.match(r"(a)?(?(1)b|c)", "ab"))
    show(re.match(r"(a)?(?(1)b|c)", "c"))
    show(re.search(r"(?i)straSSe", "a STRASSE"))
    show(re.search(r"a.c", "a\nc"))
    show(re.search(r"a.c", "a\nc", re.DOTALL))
    show(re.search(r"^b$", "a\nb\nc", re.MULTILINE))
    show(re.search(r"^b$", "a\nb\nc"))
    show(re.search(r"A B", "a b", re.IGNORECASE | re.VERBOSE))
    show(re.search(r"a b # comment", "ab", re.VERBOSE))
    show(re.search(r"\w+", "éa", re.ASCII))
    show(re.search(r"\w+", "éa"))
    show(re.search(r"(?a:\d+)", "٣٤5"))
    show(re.search(r"\d+", "٣٤5"))
    show(re.search(r"[a-c]+", "xAbCx", re.IGNORECASE))
    show(re.search(r"[^a-c]+", "AbCxy", re.IGNORECASE))
    show(re.search(r"\bfoo\b", "a foo b"))
    show(re.search(r"\Bo", "foo"))
    show(re.search(r"x*$", "ab\n"))
    show(re.search(r"\Z", "ab\n"))


if __name__ == "__main__":
    main()
