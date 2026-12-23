from __future__ import annotations

from typing import Final

from typethon import inout

WHITESPACE: Final = "\t\n\x0b\x0c\r "
LINE_ENDS: Final = "\n\r\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029"
PUNCTUATION: Final = "!\"'&.,?"
PYTHON: Final = 311


def common_prefix(margin: str, lead: str) -> str:
    k = 0
    while margin[k] == lead[k]:
        k += 1
    return margin[:k]


def common_margin(lines: list[str]) -> str:
    margin = ""
    found = False
    for line in lines:
        body = line.lstrip(" \t")
        if body == "":
            continue
        lead = line[: len(line) - len(body)]
        if not found:
            margin = lead
            found = True
        elif lead.startswith(margin):
            continue
        elif margin.startswith(lead):
            margin = lead
        else:
            margin = common_prefix(margin, lead)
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


def is_word(ch: str) -> bool:
    return ch.isalnum() or ch == "_"


def is_letter(ch: str) -> bool:
    return is_word(ch) and not ch.isdecimal()


def is_word_punct(ch: str) -> bool:
    return is_word(ch) or ch in PUNCTUATION


def dashes_end(text: str, at: int) -> int:
    end = at
    while end < len(text) and text[end] == "-":
        end += 1
    if end - at >= 2 and end < len(text) and is_word(text[end]):
        return end
    return 0


def hyphen_after(text: str, q: int) -> bool:
    n = len(text)
    if q < 2 or q >= n or text[q] != "-":
        return False
    behind = is_letter(text[q - 2]) and is_letter(text[q - 1])
    if not behind and q >= 3:
        behind = is_letter(text[q - 3]) and text[q - 2] == "-" and is_letter(text[q - 1])
    after = q + 1
    if after >= n or not behind or not is_letter(text[after]):
        return False
    if after + 1 < n and text[after + 1] == "-":
        return after + 2 < n and is_letter(text[after + 2])
    return after + 1 < n and is_letter(text[after + 1])


def chunk_end(text: str, start: int) -> int:
    n = len(text)
    if text[start] in WHITESPACE:
        end = start
        while end < n and text[end] in WHITESPACE:
            end += 1
        return end
    if start > 0 and is_word_punct(text[start - 1]) and text[start] == "-":
        run = dashes_end(text, start)
        if run > 0:
            return run
    q = start + 1
    while q < n and text[q] not in WHITESPACE:
        if hyphen_after(text, q):
            return q + 1
        if is_word_punct(text[q - 1]) and text[q] == "-" and dashes_end(text, q) > 0:
            return q
        q += 1
    return q


def split_chunks(text: str) -> list[str]:
    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = chunk_end(text, start)
        chunks.append(text[start:end])
        start = end
    return chunks


def munge(text: str) -> str:
    spaced = text.expandtabs(8)
    for ch in WHITESPACE:
        spaced = spaced.replace(ch, " ")
    return spaced


def handle_long_word(
    chunks: inout[list[str]], cur_line: inout[list[str]], cur_len: int, width: int, break_long_words: bool
) -> None:
    space_left = 1 if width < 1 else width - cur_len
    if break_long_words and (space_left > 0 or PYTHON < 313):
        end = space_left
        chunk = chunks[-1]
        if len(chunk) > space_left:
            hyphen = chunk.rfind("-", 0, space_left)
            if hyphen > 0 and chunk[:hyphen].strip("-") != "":
                end = hyphen + 1
        cur_line.append(chunk[:end])
        chunks[-1] = chunk[end:]
    elif len(cur_line) == 0:
        cur_line.append(chunks.pop())


def take_line(chunks: inout[list[str]], room: int, break_long_words: bool) -> list[str]:
    cur_line: list[str] = []
    cur_len = 0
    while len(chunks) > 0 and cur_len + len(chunks[-1]) <= room:
        cur_len += len(chunks[-1])
        cur_line.append(chunks.pop())
    if len(chunks) > 0 and len(chunks[-1]) > room:
        handle_long_word(chunks, cur_line, cur_len, room, break_long_words)
    if len(cur_line) > 0 and cur_line[-1].strip() == "":
        cur_line.pop()
    return cur_line


def wrap_chunks(
    chunks: inout[list[str]], width: int, initial_indent: str, subsequent_indent: str, break_long_words: bool
) -> list[str]:
    if width <= 0:
        raise ValueError(f"invalid width {width} (must be > 0)")
    lines: list[str] = []
    chunks.reverse()
    while len(chunks) > 0:
        lead = subsequent_indent if len(lines) > 0 else initial_indent
        if len(lines) > 0 and chunks[-1].strip() == "":
            chunks.pop()
        cur_line = take_line(chunks, width - len(lead), break_long_words)
        if len(cur_line) > 0:
            lines.append(lead + "".join(cur_line))
    return lines


def wrap(
    text: str,
    width: int = 70,
    *,
    initial_indent: str = "",
    subsequent_indent: str = "",
    break_long_words: bool = True,
) -> list[str]:
    chunks = split_chunks(munge(text))
    return wrap_chunks(chunks, width, initial_indent, subsequent_indent, break_long_words)


def fill(
    text: str,
    width: int = 70,
    *,
    initial_indent: str = "",
    subsequent_indent: str = "",
    break_long_words: bool = True,
) -> str:
    lines = wrap(
        text,
        width,
        initial_indent=initial_indent,
        subsequent_indent=subsequent_indent,
        break_long_words=break_long_words,
    )
    return "\n".join(lines)


def shorten(text: str, width: int, *, placeholder: str = " [...]") -> str:
    if width <= 0:
        raise ValueError(f"invalid width {width} (must be > 0)")
    if len(placeholder.lstrip()) > width:
        raise ValueError("placeholder too large for max width")
    chunks = split_chunks(" ".join(text.split()))
    chunks.reverse()
    line = take_line(chunks, width, True)
    size = 0
    for part in line:
        size += len(part)
    if (len(chunks) == 0 or (len(chunks) == 1 and chunks[0].strip() == "")) and size <= width:
        return "".join(line)
    while len(line) > 0:
        if line[-1].strip() != "" and size + len(placeholder) <= width:
            line.append(placeholder)
            return "".join(line)
        size -= len(line[-1])
        line.pop()
    return placeholder.lstrip()


def indent(text: str, prefix: str) -> str:
    out: list[str] = []
    start = 0
    size = len(text)
    while start < size:
        end = start
        while end < size and text[end] not in LINE_ENDS:
            end += 1
        if end < size:
            both = text[end] == "\r" and end + 1 < size and text[end + 1] == "\n"
            end += 2 if both else 1
        line = text[start:end]
        out.append(prefix + line if line.strip() != "" else line)
        start = end
    return "".join(out)


__all__ = ["dedent", "fill", "indent", "shorten", "wrap"]
