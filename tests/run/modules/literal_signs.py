import ast
from typing import Any


def read(text: str) -> str:
    try:
        value: Any = ast.literal_eval(text)
    except ValueError as e:
        return type(e).__name__
    except SyntaxError as e:
        return type(e).__name__
    return repr(value)


def main() -> None:
    for text in ["-1", "+1", "-(1)", "+(2.5)", "[-1, +2, -3]", "{'a': -0.5}"]:
        print(text, read(text))
    for text in ["--1", "+-1", "-+1", "++1", "- + 2.5", "-(+3)", "[1, ++2]", "{'a': -+0}", "--0", "-(-(1))"]:
        print(text, read(text))
    for text in ["--", "-(+", "- - 'a'"]:
        print(text, read(text))


if __name__ == "__main__":
    main()
