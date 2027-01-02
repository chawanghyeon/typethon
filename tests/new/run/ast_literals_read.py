import ast


def attempt(text: str) -> None:
    try:
        made = ast.literal_eval(text)
        print(repr(text), "->", made)
    except (SyntaxError, ValueError) as error:
        print(repr(text), type(error).__name__, error)


def main() -> None:
    for text in (
        "1", "-1", "+2", "- 3", "1_000", "0x1F", "-0b101", "0o17", "1.5", ".5", "5.", "1e3", "-1E-3", "'a'", '"b\\n"',
        "'a' 'b'", "r'\\n'", "'''x\ny'''", "b'ab\\xff'", "b'a' b'b'", "'\\x41\\u00e9\\U0001f600\\101'", "True", "None",
        "[1, 'a', None]", "(1, 2)", "(1,)", "()", "(1)", "1, 2", "[]", "{}", "{'a': [1, {'b': (2, 3)}]}", "  1  ",
        "[1,\n 2, # two\n 3]", "{'a': 1, 'a': 2,}", "", "  ", "[1", "1]", "(1]", "1 2", "[1 2]", "'a", "'''a", "01",
        "1_", "0x", "1e", "1abc", "{1 2}", "$", "\n1",
    ):
        attempt(text)
    config = ast.literal_eval("{'name': 'x', 'sizes': [1, 2], 'on': True}")
    sizes: list[int] = config["sizes"]
    print(config["name"], sum(sizes), config["on"])
    for text in ("x", "f(1)", "1 + 2", "a.b", "-'a'", "not 1", "f'{1}'"):
        try:
            print(ast.literal_eval(text))
        except ValueError:
            print(text, "ValueError")


if __name__ == "__main__":
    main()
