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
                out.append("S" + pat[i:j])
                i = j + 1
        else:
            out.append("L" + c)
    return out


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


def single(token: str, ch: str) -> bool:
    if token == "?":
        return True
    if token.startswith("L"):
        return token[1:] == ch
    stuff = token[1:]
    if stuff.startswith("!"):
        return not class_has(ch, stuff[1:])
    return class_has(ch, stuff)


def run(tokens: list[str], t: int, name: str, n: int) -> bool:
    while t < len(tokens):
        if tokens[t] == "*":
            for k in range(n, len(name) + 1):
                if run(tokens, t + 1, name, k):
                    return True
            return False
        if n >= len(name) or not single(tokens[t], name[n]):
            return False
        t += 1
        n += 1
    return n == len(name)


def fnmatchcase(name: str, pat: str) -> bool:
    return run(tokens_of(pat), 0, name, 0)


def fnmatch(name: str, pat: str) -> bool:
    return run(tokens_of(pat), 0, name, 0)


def filter(names: list[str], pat: str) -> list[str]:
    tokens = tokens_of(pat)
    return [name for name in names if run(tokens, 0, name, 0)]


__all__ = ["filter", "fnmatch", "fnmatchcase"]
