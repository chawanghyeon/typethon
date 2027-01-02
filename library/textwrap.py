from collections.abc import Callable
from typing import Final

from typethon import inout

__all__ = ["TextWrapper", "dedent", "fill", "indent", "shorten", "wrap"]

WHITESPACE: Final = "\t\n\x0b\x0c\r "
LINE_ENDS: Final = "\n\r\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029"
LOWERCASE: Final = "abcdefghijklmnopqrstuvwxyz"
PUNCTUATION: Final = "!\"'&.,?"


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


def split_at_spaces(text: str) -> list[str]:
    chunks: list[str] = []
    start = 0
    while start < len(text):
        blank = text[start] in WHITESPACE
        end = start + 1
        while end < len(text) and (text[end] in WHITESPACE) == blank:
            end += 1
        chunks.append(text[start:end])
        start = end
    return chunks


def ends_sentence(chunk: str) -> bool:
    body = chunk[:-1] if chunk.endswith(('"', "'")) else chunk
    return len(body) >= 2 and body[-1] in ".!?" and body[-2] in LOWERCASE


def fix_endings(chunks: inout[list[str]]) -> None:
    i = 0
    while i < len(chunks) - 1:
        if chunks[i + 1] == " " and ends_sentence(chunks[i]):
            chunks[i + 1] = "  "
            i += 1
        i += 1


def size_of(parts: list[str]) -> int:
    size = 0
    for part in parts:
        size += len(part)
    return size


class TextWrapper:
    width: int
    initial_indent: str
    subsequent_indent: str
    expand_tabs: bool
    replace_whitespace: bool
    fix_sentence_endings: bool
    break_long_words: bool
    drop_whitespace: bool
    break_on_hyphens: bool
    tabsize: int
    max_lines: int | None
    placeholder: str

    def __init__(
        self,
        width: int = 70,
        initial_indent: str = "",
        subsequent_indent: str = "",
        expand_tabs: bool = True,
        replace_whitespace: bool = True,
        fix_sentence_endings: bool = False,
        break_long_words: bool = True,
        drop_whitespace: bool = True,
        break_on_hyphens: bool = True,
        tabsize: int = 8,
        *,
        max_lines: int | None = None,
        placeholder: str = " [...]",
    ) -> None:
        self.width = width
        self.initial_indent = initial_indent
        self.subsequent_indent = subsequent_indent
        self.expand_tabs = expand_tabs
        self.replace_whitespace = replace_whitespace
        self.fix_sentence_endings = fix_sentence_endings
        self.break_long_words = break_long_words
        self.drop_whitespace = drop_whitespace
        self.break_on_hyphens = break_on_hyphens
        self.tabsize = tabsize
        self.max_lines = max_lines
        self.placeholder = placeholder

    def wrap(self, text: str) -> list[str]:
        spaced = munge(self, text)
        chunks = split_chunks(spaced) if self.break_on_hyphens else split_at_spaces(spaced)
        if self.fix_sentence_endings:
            fix_endings(chunks)
        return wrap_chunks(self, chunks)

    def fill(self, text: str) -> str:
        return "\n".join(self.wrap(text))


def munge(w: TextWrapper, text: str) -> str:
    spaced = text.expandtabs(w.tabsize) if w.expand_tabs else text
    if w.replace_whitespace:
        for ch in WHITESPACE:
            spaced = spaced.replace(ch, " ")
    return spaced


def handle_long_word(
    w: TextWrapper, chunks: inout[list[str]], cur_line: inout[list[str]], cur_len: int, room: int
) -> None:
    space_left = 1 if room < 1 else room - cur_len
    if w.break_long_words and space_left > 0:
        end = space_left
        chunk = chunks[-1]
        if w.break_on_hyphens and len(chunk) > space_left:
            hyphen = chunk.rfind("-", 0, space_left)
            if hyphen > 0 and chunk[:hyphen].strip("-") != "":
                end = hyphen + 1
        cur_line.append(chunk[:end])
        chunks[-1] = chunk[end:]
    elif len(cur_line) == 0:
        cur_line.append(chunks.pop())


def take_line(w: TextWrapper, chunks: inout[list[str]], room: int) -> list[str]:
    cur_line: list[str] = []
    cur_len = 0
    while len(chunks) > 0 and cur_len + len(chunks[-1]) <= room:
        cur_len += len(chunks[-1])
        cur_line.append(chunks.pop())
    if len(chunks) > 0 and len(chunks[-1]) > room:
        handle_long_word(w, chunks, cur_line, cur_len, room)
    if w.drop_whitespace and len(cur_line) > 0 and cur_line[-1].strip() == "":
        cur_line.pop()
    return cur_line


def check_room(w: TextWrapper) -> None:
    if w.width <= 0:
        raise ValueError(f"invalid width {w.width} (must be > 0)")
    most = w.max_lines
    if most is not None:
        lead = w.subsequent_indent if most > 1 else w.initial_indent
        if len(lead) + len(w.placeholder.lstrip()) > w.width:
            raise ValueError("placeholder too large for max width")


def stays_whole(w: TextWrapper, count: int, chunks: list[str], cur_line: list[str], room: int) -> bool:
    most = w.max_lines
    if most is None or count + 1 < most:
        return True
    at_end = len(chunks) == 0 or (w.drop_whitespace and len(chunks) == 1 and chunks[0].strip() == "")
    return at_end and size_of(cur_line) <= room


def cut_short(w: TextWrapper, lines: inout[list[str]], cur_line: inout[list[str]], room: int, lead: str) -> None:
    size = size_of(cur_line)
    while len(cur_line) > 0:
        if cur_line[-1].strip() != "" and size + len(w.placeholder) <= room:
            lines.append(lead + "".join(cur_line) + w.placeholder)
            return
        size -= len(cur_line[-1])
        cur_line.pop()
    if len(lines) > 0:
        before = lines[-1].rstrip()
        if len(before) + len(w.placeholder) <= w.width:
            lines[-1] = before + w.placeholder
            return
    lines.append(lead + w.placeholder.lstrip())


def wrap_chunks(w: TextWrapper, chunks: inout[list[str]]) -> list[str]:
    check_room(w)
    lines: list[str] = []
    chunks.reverse()
    while len(chunks) > 0:
        lead = w.subsequent_indent if len(lines) > 0 else w.initial_indent
        room = w.width - len(lead)
        if w.drop_whitespace and len(lines) > 0 and chunks[-1].strip() == "":
            chunks.pop()
        cur_line = take_line(w, chunks, room)
        if len(cur_line) == 0:
            continue
        if not stays_whole(w, len(lines), chunks, cur_line, room):
            cut_short(w, lines, cur_line, room, lead)
            break
        lines.append(lead + "".join(cur_line))
    return lines


def wrap(
    text: str,
    width: int = 70,
    *,
    initial_indent: str = "",
    subsequent_indent: str = "",
    expand_tabs: bool = True,
    replace_whitespace: bool = True,
    fix_sentence_endings: bool = False,
    break_long_words: bool = True,
    drop_whitespace: bool = True,
    break_on_hyphens: bool = True,
    tabsize: int = 8,
    max_lines: int | None = None,
    placeholder: str = " [...]",
) -> list[str]:
    w = TextWrapper(
        width,
        initial_indent,
        subsequent_indent,
        expand_tabs,
        replace_whitespace,
        fix_sentence_endings,
        break_long_words,
        drop_whitespace,
        break_on_hyphens,
        tabsize,
        max_lines=max_lines,
        placeholder=placeholder,
    )
    return w.wrap(text)


def fill(
    text: str,
    width: int = 70,
    *,
    initial_indent: str = "",
    subsequent_indent: str = "",
    expand_tabs: bool = True,
    replace_whitespace: bool = True,
    fix_sentence_endings: bool = False,
    break_long_words: bool = True,
    drop_whitespace: bool = True,
    break_on_hyphens: bool = True,
    tabsize: int = 8,
    max_lines: int | None = None,
    placeholder: str = " [...]",
) -> str:
    lines = wrap(
        text,
        width,
        initial_indent=initial_indent,
        subsequent_indent=subsequent_indent,
        expand_tabs=expand_tabs,
        replace_whitespace=replace_whitespace,
        fix_sentence_endings=fix_sentence_endings,
        break_long_words=break_long_words,
        drop_whitespace=drop_whitespace,
        break_on_hyphens=break_on_hyphens,
        tabsize=tabsize,
        max_lines=max_lines,
        placeholder=placeholder,
    )
    return "\n".join(lines)


def shorten(
    text: str,
    width: int,
    *,
    initial_indent: str = "",
    subsequent_indent: str = "",
    fix_sentence_endings: bool = False,
    break_long_words: bool = True,
    drop_whitespace: bool = True,
    break_on_hyphens: bool = True,
    placeholder: str = " [...]",
) -> str:
    w = TextWrapper(
        width,
        initial_indent,
        subsequent_indent,
        fix_sentence_endings=fix_sentence_endings,
        break_long_words=break_long_words,
        drop_whitespace=drop_whitespace,
        break_on_hyphens=break_on_hyphens,
        max_lines=1,
        placeholder=placeholder,
    )
    return w.fill(" ".join(text.split()))


def indent(text: str, prefix: str, predicate: Callable[[str], bool] | None = None) -> str:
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
        wanted = line.strip() != "" if predicate is None else predicate(line)
        out.append(prefix + line if wanted else line)
        start = end
    return "".join(out)
