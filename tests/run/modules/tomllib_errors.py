import tomllib

BAD = [
    "a = ",
    "a = 1\na = 2",
    "[a]\n[a]",
    'a = "x',
    "a b",
    "[a",
    "[a]]",
    "a = [1, 2",
    "a = {b = 1",
    "a = {b = 1, b = 2}",
    "x = 1979-02-30",
    "x = 0000-01-01",
    "a = 1 b = 2",
    "a = 'x\ny'",
    'a = "\\q"',
    'a = "\\uD800"',
    'a = "\\u12"',
    "a = 01",
    "a = 1__0",
    "a = .5",
    "a = tru",
    "[[a]]\n[a]",
    "a = 1\n[a]",
    "a.b = 1\n[a]",
    "a = [1]\n[[a]]",
    "a = {b = 1}\n[a.c]",
    "a = {b = 1}\na.c = 2",
    "# bad \x01 comment",
    'a = """x',
    "a = '''x",
    "a = 0x",
    "= 1",
    "[]",
    "a = 5\n\nb = ?",
]


def main() -> None:
    for text in BAD:
        try:
            print(len(tomllib.loads(text)))
        except tomllib.TOMLDecodeError as e:
            print(e)
    try:
        tomllib.loads("a = ")
    except ValueError as e:
        print("is a ValueError", e)


if __name__ == "__main__":
    main()
