from __future__ import annotations


def common_prefix(margin: str, indent: str) -> str:
    k = 0
    while margin[k] == indent[k]:
        k += 1
    return margin[:k]


def common_margin(lines: list[str]) -> str:
    margin = ""
    found = False
    for line in lines:
        body = line.lstrip(" \t")
        if body == "":
            continue
        indent = line[: len(line) - len(body)]
        if not found:
            margin = indent
            found = True
        elif indent.startswith(margin):
            continue
        elif margin.startswith(indent):
            margin = indent
        else:
            margin = common_prefix(margin, indent)
    return margin


def dedent(text: str) -> str:
    lines = text.split("\n")
    for i in range(len(lines)):
        if lines[i] != "" and lines[i].strip(" \t") == "":
            lines[i] = ""
    margin = common_margin(lines)
    if margin != "":
        for i in range(len(lines)):
            if lines[i][: len(margin)] == margin:
                lines[i] = lines[i][len(margin) :]
    return "\n".join(lines)


__all__ = ["dedent"]
