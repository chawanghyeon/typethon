import ast
from typing import Any

GOOD = [
    "1",
    "  -17",
    "+4",
    "0",
    "-0.0",
    "1_000",
    "0xDEAD_beef",
    "0o17",
    "0b101",
    "3.5",
    ".5",
    "5.",
    "1e3",
    "1_0.2_5e-1",
    "'a'",
    '"it\'s"',
    "'tab\\t nl\\n q\\' back\\\\ bell\\x07'",
    "'\\101\\u00e9\\U0001F600'",
    "r'raw\\n'",
    "u'text'",
    "'one' 'two' \"three\"",
    "'''line\nnext'''",
    "'joined \\\nline'",
    "True",
    "False",
    "None",
    "[]",
    "[1, 2.5, 'x', None, [True, []]]",
    "[1, 2,]",
    "(1)",
    "('text')",
    "{}",
    "{'a': 1, 'b': {'c': [1, 2]}, }",
    "[1,  # a comment\n 2]\n",
    "{\n  'k': -1,\n  'v': +2.5\n}",
]
WRONG = [
    "",
    "[1, 2",
    "[1 2]",
    "(1]",
    "'open",
    "'''open",
    "{'a' 1}",
    "{'a': }",
    "012",
    "1abc",
    "0xg",
    "1\n2",
    "'\\x1'",
]
REFUSED = ["name", "f(1)", "1 + 2", "-'a'", "[x for x in []]", "a.b", "'a' 'b'[0]"]


def config(text: str) -> dict[str, int]:
    held: dict[str, int] = ast.literal_eval(text)
    return held


def main() -> None:
    for text in GOOD:
        value: Any = ast.literal_eval(text)
        print(repr(value))
    for text in WRONG:
        try:
            print(ast.literal_eval(text))
        except SyntaxError:
            print("SyntaxError", repr(text))
    for text in REFUSED:
        try:
            print(ast.literal_eval(text))
        except ValueError as e:
            print("ValueError", str(e).startswith("malformed node or string on line 1: <ast."), repr(text))
    print(config("{'width': 80, 'height': 24}")["width"] + 1)
    numbers: list[int] = ast.literal_eval("[3, 1, 2]")
    print(sorted(numbers))
    point: tuple[int, str] = ast.literal_eval("(1, 'one')")
    print(point)
    pairs: list[tuple[str, float]] = ast.literal_eval("[('a', 1.5), ('b', 2.5)]")
    print(pairs[1][0], sum([p[1] for p in pairs], 0.0))


if __name__ == "__main__":
    main()
