from typethon import own

__all__ = ["fits", "fits_path", "has_magic"]


def has_magic(pattern: str) -> bool:
    return "*" in pattern or "?" in pattern or "[" in pattern


def set_end(pattern: str, start: int) -> int:
    at = start
    if pattern[at : at + 1] == "!":
        at += 1
    if pattern[at : at + 1] == "]":
        at += 1
    return pattern.find("]", at)


def chunks_of(given: str) -> list[str]:
    chunks: list[str] = []
    start, at = 0, given.find("-", 1)
    while at >= 0:
        chunks.append(given[start:at])
        start = at + 1
        at = given.find("-", at + 3)
    if start == len(given):
        chunks[-1] += "-"
    else:
        chunks.append(given[start:])
    for at in range(len(chunks) - 1, 0, -1):
        if chunks[at - 1][-1] > chunks[at][0]:
            chunks[at - 1] = chunks[at - 1][:-1] + chunks[at][1:]
            del chunks[at]
    return chunks


def in_chunks(letter: str, chunks: list[str]) -> bool:
    if chunks[0] == "":
        return False
    is_not = chunks[0][0] == "!"
    first = chunks[0][1:] if is_not else chunks[0]
    if letter in first:
        return not is_not
    for before, chunk in zip([first] + chunks[1:], chunks[1:]):
        if letter in chunk or (letter == "-" if before == "" else before[-1] <= letter <= chunk[0]):
            return not is_not
    return is_not


def in_set(letter: str, pattern: str, start: int, end: int) -> bool:
    if start + 2 < end and pattern[start + 1] == "-" and pattern[start] > pattern[start + 2]:
        return in_chunks(letter, chunks_of(pattern[start:end]))
    is_not = pattern[start] == "!"
    at = start + 1 if is_not else start
    while at < end:
        last = at + 2 if at + 2 < end and pattern[at + 1] == "-" else at
        if pattern[at] <= letter <= pattern[last]:
            return not is_not
        at = last + 1
    return is_not


def step(pattern: str, at: int, letter: str) -> int:
    if at == len(pattern):
        return 0
    wanted = pattern[at]
    if wanted == "[":
        end = set_end(pattern, at + 1)
        if end >= 0:
            return end + 1 if in_set(letter, pattern, at + 1, end) else 0
    return at + 1 if wanted in ("?", letter) else 0


def fits(name: str, pattern: str) -> bool:
    at, seen, star, mark = 0, 0, -1, 0
    while seen < len(name):
        if at < len(pattern) and pattern[at] == "*":
            star, mark = at, seen
            at += 1
            continue
        after = step(pattern, at, name[seen])
        if after > 0:
            at = after
            seen += 1
        elif star >= 0:
            mark += 1
            at, seen = star + 1, mark
        else:
            return False
    return not pattern[at:].strip("*")


def after_letter(text: str, reached: list[bool], pattern: str, at: int, end: int) -> list[bool]:
    after = [False]
    for place, letter in enumerate(text):
        if end > at + 1:
            is_met = in_set(letter, pattern, at + 1, end - 1)
        else:
            is_met = letter == pattern[at] or (pattern[at] == "?" and letter != "/")
        after.append(reached[place] and is_met)
    return after


def after_star(text: str, reached: list[bool], is_empty_too: bool) -> list[bool]:
    after = [reached[0] and is_empty_too]
    for place, letter in enumerate(text):
        is_met = letter != "/" and (after[place] or reached[place])
        after.append(is_met or (is_empty_too and reached[place + 1]))
    return after


def after_folders(text: str, reached: list[bool], is_last: bool) -> list[bool]:
    after = [reached[0]]
    is_open = False
    for place, letter in enumerate(text):
        is_inside = is_open or (is_last and reached[place])
        after.append(reached[place + 1] or (is_inside and (is_last or letter == "/")))
        is_open = is_open or reached[place]
    return after


def after_part(text: str, before: own[list[bool]], part: str) -> list[bool]:
    reached = before
    at = 0
    while at < len(part):
        close = set_end(part, at + 1) if part[at] == "[" else -1
        end = close + 1 if close >= 0 else at + 1
        if part[at] == "*":
            reached = after_star(text, reached, True)
        else:
            reached = after_letter(text, reached, part, at, end)
        at = end
    return reached


def fits_path(text: str, pattern: str, is_recursive: bool) -> bool:
    reached = [True] + [False] * len(text)
    parts = pattern.split("/")
    for at, part in enumerate(parts):
        is_last = at == len(parts) - 1
        if is_recursive and part == "**":
            reached = after_folders(text, reached, is_last)
            continue
        reached = after_star(text, reached, False) if part == "*" else after_part(text, reached, part)
        if not is_last:
            reached = after_letter(text, reached, "/", 0, 1)
    return reached[-1]
