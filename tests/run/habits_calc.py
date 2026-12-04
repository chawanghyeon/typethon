from __future__ import annotations

from dataclasses import dataclass
from typing import Self

from typethon import inout


def tokenize(text: str) -> list[str]:
    tokens: list[str] = []
    num = ""
    for ch in text:
        if ch.isdigit():
            num += ch
            continue
        if num:
            tokens.append(num)
            num = ""
        if ch in "+-*/()":
            tokens.append(ch)
    if num:
        tokens.append(num)
    return tokens


@dataclass
class Parser:
    tokens: list[str]
    pos: int

    def peek(self) -> str:
        return str(self.tokens[self.pos]) if self.pos < len(self.tokens) else ""

    def take(self: inout[Self]) -> str:
        tok = self.peek()
        self.pos += 1
        return tok

    def expr(self: inout[Self]) -> int:
        value = self.term()
        while self.peek() in ("+", "-"):
            op = self.take()
            rhs = self.term()
            value = value + rhs if op == "+" else value - rhs
        return value

    def term(self: inout[Self]) -> int:
        value = self.atom()
        while self.peek() in ("*", "/"):
            op = self.take()
            rhs = self.atom()
            value = value * rhs if op == "*" else value // rhs
        return value

    def atom(self: inout[Self]) -> int:
        tok = self.take()
        if tok == "(":
            value = self.expr()
            self.take()
            return value
        return int(tok)


def main() -> None:
    for line in ["1 + 2 * 3", "(1 + 2) * 3", "10 / 3 - 1"]:
        p = Parser(tokenize(line), 0)
        print(line, "=", p.expr())


if __name__ == "__main__":
    main()
