import sys
import typing
from typing import Literal, assert_never

from typethon import inout

Format = Literal["text", "csv"]


def shown(rows: list[str], output: Format) -> str:
    match output:
        case "text":
            return "\n".join(rows)
        case "csv":
            return ",".join(rows)
        case _:
            assert_never(output)


def write(rows: list[str], output: Format, out: inout[typing.TextIO]) -> None:
    out.write(shown(rows, output) + "\n")


def main() -> None:
    write(["a", "b"], "text", sys.stdout)
    write(["a", "b"], "csv", sys.stdout)


if __name__ == "__main__":
    main()
