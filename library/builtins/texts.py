from typing import Self

from typethon import inout


def same_text(a: str, b: str) -> bool: ...


def text_order(a: str, b: str) -> int: ...


@inner
def str_holds(whole: str, part: str) -> bool: ...


@inner
def float_text(x: float) -> str: ...


def raw_text_bytes(text: str) -> int: ...


def raw_text_letters(text: str) -> int: ...


def raw_text_byte(text: str, at: int) -> int: ...


def raw_text_new(room: int) -> str: ...


def raw_text_put(text: str, at: int, byte: int) -> None: ...


def raw_text_fill(into: str, at: int, source: str, start: int, size: int) -> None: ...


def raw_text_end(text: str, size: int, letters: int) -> str: ...


class TextMaker:
    def __init__(self) -> None:
        self.text: str = ""
        self.room: int = 0
        self.size: int = 0
        self.letters: int = 0

    def reserve(self: inout[Self], more: int) -> None:
        if self.size + more <= self.room:
            return
        room = max(self.room * 2, self.size + more, 32)
        fresh = raw_text_new(room)
        raw_text_fill(fresh, 0, self.text, 0, self.size)
        self.text = fresh
        self.room = room

    def add(self: inout[Self], text: str) -> None:
        size = raw_text_bytes(text)
        self.reserve(size)
        if size > 0:
            raw_text_fill(self.text, self.size, text, 0, size)
            self.size += size
            self.letters += raw_text_letters(text)

    def add_byte(self: inout[Self], byte: int) -> None:
        self.reserve(1)
        raw_text_put(self.text, self.size, byte)
        self.size += 1
        self.letters += 1

    def done(self: inout[Self]) -> str:
        if self.size == 0:
            return ""
        self.room = 0
        return raw_text_end(self.text, self.size, self.letters)


@inner
def str_add(a: str, b: str) -> str:
    size = raw_text_bytes(a)
    more = raw_text_bytes(b)
    if more == 0:
        return a
    if size == 0:
        return b
    text = raw_text_new(size + more)
    raw_text_fill(text, 0, a, 0, size)
    raw_text_fill(text, size, b, 0, more)
    return raw_text_end(text, size + more, raw_text_letters(a) + raw_text_letters(b))


@inner
def str_times(text: str, count: int) -> str:
    maker = TextMaker()
    if count <= 0 or raw_text_bytes(text) == 0:
        return maker.done()
    maker.reserve(raw_text_bytes(text) * count)
    for _ in range(count):
        maker.add(text)
    return maker.done()


def times_str(count: int, text: str) -> str:
    return str_times(text, count)


def show_int(out: inout[TextMaker], n: int) -> None:
    if n == -9223372036854775808:
        out.add("-9223372036854775808")
        return
    left = n
    if left < 0:
        out.add_byte(45)
        left = -left
    size = 1
    while size < 1000000000000000000 and left // size >= 10:
        size *= 10
    while size > 0:
        out.add_byte(48 + left // size % 10)
        size //= 10


def show_float(out: inout[TextMaker], x: float) -> None:
    out.add(float_text(x))


def show_bool(out: inout[TextMaker], value: bool) -> None:
    out.add("True" if value else "False")


def show_str(out: inout[TextMaker], text: str) -> None:
    out.add(quoted_text(text))


def quoted_text(text: str) -> str: ...


@inner
def int_text(n: int) -> str:
    maker = TextMaker()
    show_int(maker, n)
    return maker.done()
