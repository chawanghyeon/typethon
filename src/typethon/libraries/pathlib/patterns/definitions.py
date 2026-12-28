from __future__ import annotations


def class_end(pat: str, i: int) -> int:
    j = i
    if j < len(pat) and pat[j] == "!":
        j += 1
    if j < len(pat) and pat[j] == "]":
        j += 1
    while j < len(pat) and pat[j] != "]":
        j += 1
    return j


def class_start(pat: str, i: int, end: int) -> int:
    if pat[i] == "!":
        return i
    k = i
    while k + 2 < end and pat[k + 1] == "-" and pat[k] > pat[k + 2]:
        k += 3
    return k


def class_has(ch: str, items: str) -> bool:
    k = 0
    while k < len(items):
        if k + 2 < len(items) and items[k + 1] == "-":
            if items[k] <= ch and ch <= items[k + 2]:
                return True
            k += 3
        else:
            if items[k] == ch:
                return True
            k += 1
    return False


def tokens_of(pat: str) -> list[str]:
    out: list[str] = []
    i = 0
    while i < len(pat):
        c = pat[i]
        i += 1
        if c == "*":
            if len(out) == 0 or out[-1] != "*":
                out.append("*")
        elif c == "?":
            out.append("?")
        elif c == "[":
            j = class_end(pat, i)
            if j >= len(pat):
                out.append("L[")
            else:
                out.append("S" + pat[class_start(pat, i, j) : j])
                i = j + 1
        else:
            out.append("L" + c)
    return out


def fits(token: str, ch: str) -> bool:
    if token == "?":
        return True
    if token.startswith("L"):
        return token[1:] == ch
    items = token[1:]
    if items.startswith("!"):
        return not class_has(ch, items[1:])
    return class_has(ch, items)


def matched(tokens: list[str], name: str) -> bool:
    t = 0
    n = 0
    star = -1
    mark = 0
    while n < len(name):
        if t < len(tokens) and tokens[t] == "*":
            star = t
            mark = n
            t += 1
        elif t < len(tokens) and fits(tokens[t], name[n]):
            t += 1
            n += 1
        elif star >= 0:
            mark += 1
            n = mark
            t = star + 1
        else:
            return False
    while t < len(tokens) and tokens[t] == "*":
        t += 1
    return t == len(tokens)


def wild(name: str, pat: str) -> bool:
    return matched(tokens_of(pat), name)


def has_wild(seg: str) -> bool:
    return "*" in seg or "?" in seg or "[" in seg
