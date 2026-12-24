from dataclasses import dataclass
from typing import Self

from typethon import inout, own


@dataclass
class Token:
    kind: str
    value: int


def tokenize(text: str) -> list[Token]:
    tokens: list[Token] = []
    i = 0
    while i < len(text):
        c = text[i]
        if c.isdigit():
            j = i + 1
            while j < len(text) and text[j].isdigit():
                j += 1
            tokens.append(Token("number", int(text[i:j])))
            i = j
        else:
            if not c.isspace():
                tokens.append(Token(c, 0))
            i += 1
    return tokens


class Parser:
    def __init__(self, tokens: own[list[Token]]) -> None:
        self.tokens: list[Token] = tokens
        self.at: int = 0

    def peek(self) -> str:
        if self.at < len(self.tokens):
            return self.tokens[self.at].kind
        return "end"

    def expression(self: inout[Self]) -> int:
        value = self.term()
        while self.peek() in ("+", "-"):
            operator = self.peek()
            self.at += 1
            right = self.term()
            value = value + right if operator == "+" else value - right
        return value

    def term(self: inout[Self]) -> int:
        value = self.factor()
        while self.peek() in ("*", "/"):
            operator = self.peek()
            self.at += 1
            right = self.factor()
            value = value * right if operator == "*" else value // right
        return value

    def factor(self: inout[Self]) -> int:
        kind = self.peek()
        if kind == "number":
            value = self.tokens[self.at].value
            self.at += 1
            return value
        if kind == "-":
            self.at += 1
            return -self.factor()
        if kind == "(":
            self.at += 1
            value = self.expression()
            self.at += 1
            return value
        raise ValueError(f"unexpected {kind}")


def make_lines(n: int, seed: int) -> list[str]:
    operators = ["+", "-", "*"]
    lines: list[str] = []
    for _ in range(n):
        seed = (seed * 1103515245 + 12345) % 2147483648
        a = seed % 997
        b = seed // 7 % 89 + 1
        c = seed // 31 % 1000
        first = operators[seed // 3 % 3]
        second = operators[seed // 11 % 3]
        lines.append(f"({a} {first} {b}) * {c} {second} ({c} / {b} - {a}) * -{b}")
    return lines


def main() -> None:
    n_lines = 1500
    n_tokens = 0
    total = 0
    smallest = 0
    for line in make_lines(n_lines, 13):
        tokens = tokenize(line)
        n_tokens += len(tokens)
        value = Parser(tokens).expression()
        total += value
        smallest = min(smallest, value)
    print(n_tokens, total, smallest)


if __name__ == "__main__":
    main()
