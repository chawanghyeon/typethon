from typethon import inout


def spaces(text: str) -> dict[int, int]:
    return dict.fromkeys(map(ord, text), ord(" "))


def noted(name: str, made: inout[list[str]]) -> str:
    made.append(name)
    return name


def names(made: inout[list[str]]) -> list[str]:
    made.append("keys")
    return ["x", "y"]


BLANKS = dict.fromkeys(map(ord, "\t\n"), ord(" "))


def main() -> None:
    print(spaces("aba"), BLANKS)
    made: list[str] = []
    table = dict.fromkeys(names(made), noted("value", made))
    print(table, made)
    print(dict.fromkeys(range(len(made)), len(noted("one more", made))), len(made))
    print(dict.fromkeys(made[1:], noted("last", made)), dict.fromkeys(made, noted("seen", made)))
    n = 4
    print(dict.fromkeys(range(3), n * 2 + 1), dict.fromkeys("ab", str(n) + "!"))
    print(dict.fromkeys((k for k in "abc" if k != "b"), len("four")))


if __name__ == "__main__":
    main()
