from dataclasses import dataclass

from typethon import inout
from typing import Self

LOG = "log"


@dataclass
class Out:
    text: str = ""

    def put(self: inout[Self], more: str) -> None:
        self.text += more
        self.text += "\n"

    def twice(self: inout[Self]) -> str:
        self.text += "x"
        return "<" + self.text + ">"


def note() -> str:
    global LOG
    LOG += "!"
    return "é"


def main() -> None:
    global LOG
    s = "a"
    t = s
    s += "b"
    s += s
    u = s
    s += "é" * 3
    print(s, t, u, len(s), s[2:5], s[-1])
    LOG += note()
    print(LOG)
    out = Out()
    out.put("one")
    out.put(s)
    twice = out.twice()
    out.text += twice
    print(out)
    parts = ["x"]
    for i in range(200):
        s += str(i) + parts[0]
    print(len(s), s[-9:], s.find("150"), s.count("x"))
    print(-9223372036854775807 - 1, 0, 7, 10, 99, 100, -5, f"{12345678901}")
    print("  a b\tc  d ".split(), " a  b c ".split(None, 1), "é b".split(), "".split(), "x".split())
    big = ""
    for i in range(3000):
        big += "0123456789"
    print(len(big), big[29995:], big == "0123456789" * 3000)


if __name__ == "__main__":
    main()
