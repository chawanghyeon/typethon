from collections.abc import Generator
from io import StringIO
from tokenize import COMMENT, DEDENT, INDENT, NEWLINE, NL, OP, TokenInfo, generate_tokens

Place = tuple[int, int]
OPENING, CLOSING = ("(", "[", "{"), (")", "]", "}")
UNSEEN = (COMMENT, NL, NEWLINE, INDENT, DEDENT)
JOINS = {"(": "", ",": " "}


def tokens_from(text: str, line: int, col: int) -> Generator[tuple[TokenInfo, int, Place]]:
    rest = text.encode().splitlines(keepends=True)[line - 1 :]
    rows = [(b" " * col + row[col:]).decode() for row in rest[:1]] + [row.decode() for row in rest[1:]]
    depth = 0
    for token in generate_tokens(StringIO("".join(rows)).readline):
        depth += (token.string in OPENING) - (token.string in CLOSING) if token.type == OP else 0
        row, column = token.end
        yield token, depth, (line + row - 1, len("".join(rows[row - 1 : row])[:column].encode()))


def params_end(text: str, start: Place) -> Place | None:
    found = tokens_from(text, *start)
    return next((place for token, depth, place in found if token.string == ")" and depth == 0), None)


def argument_end(text: str, start: Place, end: Place) -> tuple[Place, str] | None:
    last, place = "", start
    for token, depth, after in tokens_from(text, *start):
        if after >= end:
            return (place, JOINS.get(last, ", ")) if after == end and token.string == ")" else None
        if depth == 1 and token.string == "for":
            return None
        if token.type not in UNSEEN:
            last, place = token.string, after
    return None
