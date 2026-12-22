def search(s: str, sub: str) -> None:
    print(
        s.find(sub),
        s.find(sub, 1),
        s.find(sub, -3),
        s.find(sub, 1, -1),
        s.find(sub, 0, 2),
        s.find(sub, 9, 3),
        s.find(sub, -100, 100),
    )
    print(
        s.rfind(sub),
        s.rfind(sub, 1),
        s.rfind(sub, -3),
        s.rfind(sub, 1, -1),
        s.rfind(sub, 0, 2),
        s.rfind(sub, 9, 3),
        s.rfind(sub, -100, 100),
    )
    print(
        s.count(sub),
        s.count(sub, 1),
        s.count(sub, -3),
        s.count(sub, 1, -1),
        s.count(sub, 0, 2),
        s.count(sub, 9, 3),
        s.count(sub, 5, 100),
    )
    print(
        s.startswith(sub),
        s.startswith(sub, 1),
        s.startswith(sub, -3),
        s.startswith(sub, 1, -1),
        s.startswith(sub, 0, 2),
        s.startswith(sub, 9),
        s.endswith(sub),
        s.endswith(sub, 1),
        s.endswith(sub, -3),
        s.endswith(sub, 1, -1),
        s.endswith(sub, 0, 2),
        s.endswith(sub, 9),
    )


def tried(s: str, sub: str) -> None:
    try:
        print(s.index(sub, 1, 5), s.rindex(sub, 1, 5))
    except ValueError as e:
        print("ValueError", e)
    try:
        print(s.rindex(sub))
    except ValueError as e:
        print("ValueError", e)
    try:
        print(s.index(sub, 3))
    except ValueError as e:
        print("ValueError", e)


def main() -> None:
    for s in ["abcabcab", "héllo wörld héllo", "日本語日本語", "", "a", "ééé"]:
        for sub in ["", "a", "ab", "é", "日本", "l", "héllo", "zz", "ö"]:
            search(s, sub)
            tried(s, sub)
    prefixes: tuple[str, ...] = ("ab", "日", "hé")
    empty: tuple[str, ...] = ("zz",)
    for s in ["abcabc", "日本語", "héllo", "xyz", ""]:
        print(s.startswith(prefixes), s.startswith(("x", "y")), s.startswith(prefixes, 1), s.startswith(empty))
        print(s.endswith(("bc", "語", "llo")), s.endswith(prefixes, 0, 2), s.endswith(("",), 7), s.endswith(("c",), -1))
    for s in ["abc", "ab", "", "héllo", "ababab"]:
        print(s.removeprefix("ab"), s.removeprefix(""), s.removeprefix("hé"), s.removeprefix(s))
        print(s.removesuffix("ab"), s.removesuffix(""), s.removesuffix("llo"), s.removesuffix(s))
    tabs = "a\tbc\td\n\te\r\tf\t\tgé\th"
    print(repr(tabs.expandtabs()), repr(tabs.expandtabs(4)), repr(tabs.expandtabs(1)), repr(tabs.expandtabs(0)))
    print(repr(tabs.expandtabs(-3)), repr("".expandtabs()), repr("no tabs".expandtabs(100)), repr("\t".expandtabs(3)))


if __name__ == "__main__":
    main()
