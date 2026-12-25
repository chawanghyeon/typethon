from __future__ import annotations

from typing import Final

PYTHON: Final = 311
WIDEST: Final = 9223372036854775807


def without_lead(line: str) -> str:
    return line.lstrip(" ") if PYTHON >= 313 else line.lstrip()


def margin_of(lines: list[str]) -> int:
    margin = WIDEST
    for i in range(1, len(lines)):
        content = len(without_lead(lines[i]))
        if content > 0:
            margin = min(margin, len(lines[i]) - content)
    return margin


def cleandoc(doc: str) -> str:
    lines = doc.expandtabs().split("\n")
    margin = margin_of(lines)
    lines[0] = without_lead(lines[0])
    if margin < WIDEST:
        for i in range(1, len(lines)):
            lines[i] = lines[i][margin:]
    first = 0
    last = len(lines)
    while last > first and lines[last - 1] == "":
        last -= 1
    while first < last and lines[first] == "":
        first += 1
    return "\n".join(lines[first:last])


__all__ = ["cleandoc"]
