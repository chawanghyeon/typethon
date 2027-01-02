def str_expandtabs(text: str, tabsize: int = 8) -> str:
    made: list[str] = []
    column = 0
    for letter in text:
        if letter == "\t":
            if tabsize > 0:
                size = tabsize - column % tabsize
                made.append(" " * size)
                column += size
            continue
        made.append(letter)
        column = 0 if letter in "\n\r" else column + 1
    return "".join(made)


def str_istitle(text: str) -> bool:
    was_cased = False
    found = False
    for letter in text:
        if letter.islower():
            if not was_cased:
                return False
            was_cased = True
            found = True
        elif letter.isupper() or letter.lower() != letter:
            if was_cased:
                return False
            was_cased = True
            found = True
        else:
            was_cased = False
    return found


def str_isprintable(text: str) -> bool:
    return str_is(text, 10)


def str_rpartition(text: str, sep: str) -> tuple[str, str, str]:
    if sep == "":
        raise ValueError("empty separator")
    at = str_rfind(text, sep)
    if at < 0:
        return "", "", text
    return text[:at], sep, text[at + len(sep) :]


def words_from_end(text: str, most: int) -> list[str]:
    made: list[str] = []
    end = len(text)
    while True:
        while end > 0 and text[end - 1].isspace():
            end -= 1
        if end == 0:
            break
        if len(made) == most:
            made.append(text[:end])
            break
        start = end
        while start > 0 and not text[start - 1].isspace():
            start -= 1
        made.append(text[start:end])
        end = start
    made.reverse()
    return made


def str_rsplit(text: str, sep: str | None = None, maxsplit: int = -1) -> list[str]:
    if sep is None:
        return text.split() if maxsplit < 0 else words_from_end(text, maxsplit)
    if sep == "":
        raise ValueError("empty separator")
    made: list[str] = []
    end = len(text)
    while len(made) != maxsplit:
        at = str_rfind(text, sep, 0, end)
        if at < 0:
            break
        made.append(text[at + len(sep) : end])
        end = at
    made.append(text[:end])
    made.reverse()
    return made


def cut_between(text: str, start: int | None, stop: int | None) -> str | None:
    size = len(text)
    first = 0 if start is None else start
    last = size if stop is None else stop
    first = max(first + size, 0) if first < 0 else first
    last = max(last + size, 0) if last < 0 else min(last, size)
    return None if first > last else text[first:last]


def str_count__2(text: str, part: str, start: int | None) -> int:
    cut = cut_between(text, start, len(text))
    return 0 if cut is None else cut.count(part)


def str_count__3(text: str, part: str, start: int | None, stop: int | None) -> int:
    cut = cut_between(text, start, stop)
    return 0 if cut is None else cut.count(part)


def str_rindex(text: str, part: str, start: int | None = None, stop: int | None = None) -> int:
    at = str_rfind(text, part, start, stop)
    if at < 0:
        raise ValueError("substring not found")
    return at


def any_stands(text: str, parts: str | tuple[str, ...], start: int, stop: int, last: bool) -> bool:
    if isinstance(parts, str):
        return stands_at(text, parts, start, stop, last)
    for part in parts:
        if stands_at(text, part, start, stop, last):
            return True
    return False


def stands_between(
    text: str, parts: str | tuple[str, ...], start: int | None, stop: int | None, last: bool
) -> bool:
    size = len(text)
    first = 0 if start is None else start
    end = size if stop is None else stop
    first = max(first + size, 0) if first < 0 else first
    end = max(end + size, 0) if end < 0 else min(end, size)
    return first <= end and any_stands(text, parts, letter_byte(text, first), letter_byte(text, end), last)


def str_startswith__1(text: str, part: str | tuple[str, ...]) -> bool:
    return any_stands(text, part, 0, raw_text_bytes(text), False)


def str_startswith(text: str, part: str | tuple[str, ...], start: int | None, stop: int | None = None) -> bool:
    return stands_between(text, part, start, stop, False)


def str_endswith__1(text: str, part: str | tuple[str, ...]) -> bool:
    return any_stands(text, part, 0, raw_text_bytes(text), True)


def str_endswith(text: str, part: str | tuple[str, ...], start: int | None, stop: int | None = None) -> bool:
    return stands_between(text, part, start, stop, True)


def mapped_letter(other: int | str | None) -> str:
    if other is None:
        return ""
    if isinstance(other, str):
        return other
    if other < 0 or other > 1114111:
        raise ValueError("character mapping must be in range(0x110000)")
    return chr(other)


def key_letter(key: int | str) -> int:
    if isinstance(key, str):
        if len(key) != 1:
            raise ValueError("string keys in translate table must be of length 1")
        return ord(key)
    return key


def str_translate[V](text: str, table: dict[int, V]) -> str:
    made: list[str] = []
    for letter in text:
        number = ord(letter)
        made.append(mapped_letter(table[number]) if number in table else letter)
    return "".join(made)


def str_of_maketrans__1[K, V](table: dict[K, V]) -> dict[int, V]:
    made: dict[int, V] = {}
    for key in table:
        made[key_letter(key)] = table[key]
    return made


def str_of_maketrans__2(before: str, after: str) -> dict[int, int]:
    if len(before) != len(after):
        raise ValueError("the first two maketrans arguments must have equal length")
    made: dict[int, int] = {}
    for a, b in zip(before, after):
        made[ord(a)] = ord(b)
    return made


def str_of_maketrans__3(before: str, after: str, gone: str) -> dict[int, int | None]:
    if len(before) != len(after):
        raise ValueError("the first two maketrans arguments must have equal length")
    made: dict[int, int | None] = {}
    for a, b in zip(before, after):
        made[ord(a)] = ord(b)
    for letter in gone:
        made[ord(letter)] = None
    return made
