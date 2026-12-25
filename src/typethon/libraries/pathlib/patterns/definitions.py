from __future__ import annotations


def one(c: str, pat: str, j: int) -> int:
    ch = pat[j]
    if ch == "?":
        return j + 1
    if ch == "[":
        end = class_end(pat, j)
        if end < 0:
            return j + 1 if c == "[" else -1
        return end + 1 if in_class(c, pat, j + 1, end) else -1
    return j + 1 if c == ch else -1


def class_end(pat: str, j: int) -> int:
    k = j + 1
    if k < len(pat) and pat[k] == "!":
        k += 1
    if k < len(pat) and pat[k] == "]":
        k += 1
    while k < len(pat) and pat[k] != "]":
        k += 1
    return k if k < len(pat) else -1


def in_class(c: str, pat: str, start: int, end: int) -> bool:
    k = start
    negate = pat[k] == "!"
    if negate:
        k += 1
    found = False
    while k < end:
        if k + 2 < end and pat[k + 1] == "-":
            if pat[k] <= c and c <= pat[k + 2]:
                found = True
            k += 3
        else:
            if pat[k] == c:
                found = True
            k += 1
    return found != negate


def wild(name: str, pat: str) -> bool:
    i = 0
    j = 0
    star = -1
    mark = 0
    while i < len(name):
        if j < len(pat) and pat[j] == "*":
            star = j
            mark = i
            j += 1
            continue
        step = one(name[i], pat, j) if j < len(pat) else -1
        if step >= 0:
            i += 1
            j = step
        elif star >= 0:
            mark += 1
            i = mark
            j = star + 1
        else:
            return False
    while j < len(pat) and pat[j] == "*":
        j += 1
    return j == len(pat)


def has_wild(seg: str) -> bool:
    return "*" in seg or "?" in seg or "[" in seg
