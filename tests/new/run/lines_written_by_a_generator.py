from typethon import inout
import io
from typing import TextIO, Self


class Loud(io.StringIO):
    def write(self: inout[Self], text: str) -> int:
        return super().write(text.upper())


def fill(out: inout[TextIO]) -> None:
    out.writelines(f"{n}\n" for n in range(3))
    out.writelines(["a", "b"])


def main() -> None:
    out = io.StringIO()
    fill(out)
    print(out.getvalue())
    loud = Loud()
    fill(loud)
    loud.writelines(c for c in "xyz")
    print(loud.getvalue())


if __name__ == "__main__":
    main()
