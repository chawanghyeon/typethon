from contextlib import redirect_stdout
from typing import Self

from typethon import inout


class Lines:
    def __init__(self) -> None:
        self.lines: list[str] = []

    def write(self: inout[Self], text: str) -> int:
        self.lines.append(text)
        return len(text)

    def flush(self) -> None:
        pass


def main() -> None:
    out = Lines()
    with redirect_stdout(out):
        print("hello")
    print(out.lines)


if __name__ == "__main__":
    main()
