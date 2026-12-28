import ast
import tomllib
from typing import Any

DOCUMENT = """
least = -9223372036854775808
split = -9_223_372_036_854_775_808 # the least
most = +9223372036854775807
past = 9223372036854775808
far = [-12345678901234567890, 100000000000000000000]
nothing = -0
hex = 0x7fff_ffff_ffff_ffff
"""


def main() -> None:
    document: dict[str, Any] = tomllib.loads(DOCUMENT)
    print(document)
    least: int = document["least"]
    split: int = document["split"]
    most: int = document["most"]
    print(least + 1, split == least, most - 1)
    for text in ("-9223372036854775808", "-0x8000000000000000", "0x8000_0000_0000_0000", "-0b11", "0x0", "+0o17"):
        value: Any = ast.literal_eval(text)
        print(value)
    try:
        print(ast.literal_eval("0b12"))
    except SyntaxError:
        print("refused")


if __name__ == "__main__":
    main()
