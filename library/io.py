from typing import Self

from typethon import inout

__all__ = [
    "DEFAULT_BUFFER_SIZE",
    "SEEK_CUR",
    "SEEK_END",
    "SEEK_SET",
    "BytesIO",
    "StringIO",
    "TextIOWrapper",
    "UnsupportedOperation",
    "open",
]
__lacks__ = {
    "BufferedRandom": "write `BinaryIO` of `typing`, the type of a file opened in binary mode",
    "BufferedReader": "write `BinaryIO` of `typing`, the type of a file opened in binary mode",
    "BufferedWriter": "write `BinaryIO` of `typing`, the type of a file opened in binary mode",
    "FileIO": "write `open(path, \"rb\")`",
    "TextIOBase": "write `TextIO` of `typing`",
    "IOBase": "write `TextIO` or `BinaryIO` of `typing`",
}

DEFAULT_BUFFER_SIZE = 131072
SEEK_SET = 0
SEEK_CUR = 1
SEEK_END = 2
CLOSED = "I/O operation on closed file"


class StringIO(TextIO):
    def __init__(self, initial_value: str | None = "", newline: str | None = "\n") -> None:
        if newline not in (None, "", "\n", "\r", "\r\n"):
            raise ValueError(f"illegal newline value: {newline!r}")
        super().__init__(cell(OpenFile(None, "r+", -1, False)), "r+", "utf-8", "strict", newline, False)
        self.__made: TextMaker = TextMaker()
        self.__place: int = 0
        self.__letter: int = 0
        self.__newline: str | None = newline
        self.__is_shut: bool = False
        if initial_value is not None:
            self.write(initial_value)
            self.__place = 0
            self.__letter = 0

    def __repr__(self) -> str:
        return "<_io.StringIO object>"

    @property
    def name(self) -> str:
        raise AttributeError("'_io.StringIO' object has no attribute 'name'")

    @property
    def mode(self) -> str:
        raise AttributeError("'_io.StringIO' object has no attribute 'mode'")

    @property
    def buffer(self) -> BinaryIO:
        raise AttributeError("'_io.StringIO' object has no attribute 'buffer'")

    @property
    def closed(self) -> bool:
        return self.__is_shut

    @property
    def line_buffering(self) -> bool:
        self.__is_open()
        return False

    @inner
    def __is_open(self) -> None:
        if self.__is_shut:
            raise ValueError(CLOSED)

    def __enter__(self) -> Self:
        if self.__is_shut:
            raise ValueError(f"{CLOSED}.")
        return self

    def __exit__(self: inout[Self], *exc: object) -> None:
        self.close()

    def __iter__(self) -> Self:
        if self.__is_shut:
            raise ValueError(f"{CLOSED}.")
        return self

    def __next__(self: inout[Self]) -> str:
        line = self.readline()
        if line == "":
            raise StopIteration
        return line

    def close(self: inout[Self]) -> None:
        self.__is_shut = True
        self.shut()
        self.__made = TextMaker()

    def flush(self: inout[Self]) -> None:
        if self.__is_shut:
            raise ValueError(f"{CLOSED}.")

    def fileno(self) -> int:
        raise UnsupportedOperation("fileno")

    def isatty(self) -> bool:
        if self.__is_shut:
            raise ValueError(f"{CLOSED}.")
        return False

    def readable(self) -> bool:
        self.__is_open()
        return True

    def writable(self) -> bool:
        self.__is_open()
        return True

    def seekable(self) -> bool:
        self.__is_open()
        return True

    @inner
    def __seen(self) -> str:
        made = self.__made
        return raw_text_end(made.text, made.size, made.letters) if made.size > 0 else ""

    @inner
    def sunk(self: inout[Self]) -> int:
        self.__is_open()
        return self.sinks()

    @inner
    def __drain(self: inout[Self]) -> None:
        self.__is_open()
        sink = self.printed()
        if sink > 0:
            text = sink_seen(sink)
            sink_clear(sink, False)
            self.write(text)

    @inner
    def __with_printed(self, sink: int) -> StringIO:
        whole = StringIO(self.__seen(), "")
        whole.seek(self.__letter)
        whole.__newline = self.__newline
        whole.write(sink_seen(sink))
        return whole

    def getvalue(self) -> str:
        self.__is_open()
        sink = self.printed()
        if sink > 0:
            return self.__with_printed(sink).getvalue()
        return bytes_text(self.__seen(), 0, self.__made.size)

    def tell(self) -> int:
        self.__is_open()
        sink = self.printed()
        if sink > 0:
            return self.__with_printed(sink).tell()
        return self.__letter

    def seek(self: inout[Self], cookie: int, whence: int = 0) -> int:
        self.__drain()
        if whence < 0 or whence > 2:
            raise ValueError(f"Invalid whence ({whence}, should be 0, 1 or 2)")
        if whence == 0 and cookie < 0:
            raise ValueError(f"Negative seek position {cookie}")
        if whence > 0 and cookie != 0:
            raise OSError("Can't do nonzero cur-relative seeks")
        if whence == 0:
            self.__letter = cookie
            self.__place = self.__place_of(cookie)
        elif whence == 2:
            self.__letter = self.__made.letters
            self.__place = self.__made.size
        return self.__letter

    @inner
    def __place_of(self, letter: int) -> int:
        made = self.__made
        if letter >= made.letters:
            return made.size
        if made.letters == made.size:
            return letter
        return letters_on(self.__seen(), 0, letter, made.size)

    @inner
    def __taken(self: inout[Self], end: int) -> str:
        part = bytes_text(self.__seen(), self.__place, end)
        self.__place = end
        self.__letter += len(part)
        return part

    @inner
    def __end_after(self, size: int | None, end: int) -> int:
        made = self.__made
        if size is None or size < 0 or size >= end - self.__place:
            return end
        if made.letters == made.size:
            return self.__place + size
        return letters_on(self.__seen(), self.__place, size, end)

    def read(self: inout[Self], size: int | None = -1) -> str:
        self.__drain()
        if self.__letter >= self.__made.letters:
            return ""
        return self.__taken(self.__end_after(size, self.__made.size))

    def readline(self: inout[Self], size: int | None = -1) -> str:
        self.__drain()
        made = self.__made
        if self.__letter >= made.letters:
            return ""
        newline = self.__newline
        end = newline_end(self.__seen(), self.__place, "\n" if newline is None else newline)
        return self.__taken(self.__end_after(size, made.size if end < 0 else end))

    def readlines(self: inout[Self], hint: int | None = -1) -> list[str]:
        lines: list[str] = []
        size = 0
        while hint is None or hint <= 0 or size <= hint:
            line = self.readline()
            if line == "":
                break
            size += len(line)
            lines.append(line)
        return lines

    @inner
    def __cut(self: inout[Self], start: int, end: int, part: str) -> None:
        made = self.__made
        size = raw_text_bytes(part)
        if size == end - start and raw_text_letters(part) == letters_in(self.__seen(), start, end):
            raw_text_fill(made.text, start, part, 0, size)
            return
        fresh = TextMaker()
        whole = self.__seen()
        fresh.add(bytes_text(whole, 0, start))
        fresh.add(part)
        fresh.add(bytes_text(whole, end, made.size))
        self.__made = fresh

    def write(self: inout[Self], text: str) -> int:
        self.__drain()
        sent = text
        newline = self.__newline
        if newline is None:
            sent = sent.replace("\r\n", "\n").replace("\r", "\n")
        elif newline != "" and newline != "\n":
            sent = sent.replace("\n", newline)
        if sent == "":
            return len(text)
        if self.__letter > self.__made.letters:
            self.__made.add("\0" * (self.__letter - self.__made.letters))
            self.__place = self.__made.size
        if self.__place == self.__made.size:
            self.__made.add(sent)
        else:
            self.__cut(self.__place, self.__end_after(len(sent), self.__made.size), sent)
        self.__letter += len(sent)
        self.__place += raw_text_bytes(sent)
        return len(text)

    def truncate(self: inout[Self], size: int | None = None) -> int:
        self.__drain()
        long = self.__letter if size is None else size
        if long < 0:
            raise ValueError(f"Negative size value {long}")
        if long < self.__made.letters:
            self.__cut(self.__place_of(long), self.__made.size, "")
            self.__place = min(self.__place, self.__made.size)
        return long


class Memory:
    def __init__(self) -> None:
        self.made: bytearray = bytearray()
        self.place: int = 0
        self.is_shut: bool = False

    def put(self: inout[Self], part: bytes) -> None:
        size = len(part)
        if size == 0:
            return
        long = len(self.made)
        if self.place > long:
            self.made.add_bytes(bytes("\0" * (self.place - long)))
        if self.place == len(self.made):
            self.made.add_bytes(part)
        else:
            self.made.replace_part(self.place, min(size, long - self.place), part)
        self.place += size


class MemoryFile(OpenFile):
    def __init__(self, memory: Cell[Memory]) -> None:
        super().__init__(None, "r+", 0, False)
        self.is_closed = False
        self.memory: Cell[Memory] = memory

    def pull(self: inout[Self], into: str, at: int, room: int) -> int:
        memory = self.memory.at()
        size = max(min(room, len(memory.made) - memory.place), 0)
        raw_text_fill(into, at, memory.made.text, memory.place, size)
        memory.place += size
        return size

    def push(self: inout[Self], data: str, at: int, count: int) -> int:
        self.memory.at().put(bytes(bytes_new(data, at, count)))
        return count

    def move(self: inout[Self], by: int, whence: int) -> int:
        memory = self.memory.at()
        place = by + (memory.place if whence == 1 else len(memory.made) if whence == 2 else 0)
        if place < 0 and whence == 0:
            raise ValueError(f"negative seek value {by}")
        memory.place = max(place, 0)
        return memory.place

    def rest(self: inout[Self]) -> int:
        memory = self.memory.at()
        return max(len(memory.made) - memory.place, 0)

    def cut(self: inout[Self], size: int) -> int:
        memory = self.memory.at()
        if size < len(memory.made):
            del memory.made[size:]
        return 0

    def end(self: inout[Self]) -> int:
        return 0


class BytesIO(BinaryIO):
    def __init__(self, initial_bytes: bytes | bytearray | None = None) -> None:
        memory = cell(Memory())
        super().__init__(MemoryFile(memory), "r+")
        self.__memory: Cell[Memory] = memory
        if initial_bytes is not None:
            memory.at().made.add_bytes(bytes_seen(initial_bytes))

    def __repr__(self) -> str:
        return "<_io.BytesIO object>"

    @property
    def name(self) -> str:
        raise AttributeError("'_io.BytesIO' object has no attribute 'name'")

    @property
    def mode(self) -> str:
        raise AttributeError("'_io.BytesIO' object has no attribute 'mode'")

    @property
    def closed(self) -> bool:
        return self.__memory.at().is_shut

    @inner
    def __is_open(self) -> None:
        if self.__memory.at().is_shut:
            raise ValueError(f"{CLOSED}.")

    def __enter__(self) -> Self:
        self.__is_open()
        return self

    def __exit__(self: inout[Self], *exc: object) -> None:
        self.close()

    def __iter__(self) -> Self:
        self.__is_open()
        return self

    def __next__(self: inout[Self]) -> bytes:
        line = self.readline()
        if len(line) == 0:
            raise StopIteration
        return line

    def close(self: inout[Self]) -> None:
        self.__memory.at().is_shut = True
        self.__memory.at().made = bytearray()
        self.stream().at().is_closed = True

    def flush(self: inout[Self]) -> None:
        self.__is_open()

    def fileno(self) -> int:
        raise UnsupportedOperation("fileno")

    def isatty(self) -> bool:
        self.__is_open()
        return False

    def readable(self) -> bool:
        self.__is_open()
        return True

    def writable(self) -> bool:
        self.__is_open()
        return True

    def seekable(self) -> bool:
        self.__is_open()
        return True

    def getvalue(self) -> bytes:
        self.__is_open()
        return self.__memory.at().made.__bytes__()

    def tell(self) -> int:
        self.__is_open()
        return self.__memory.at().place

    def seek(self: inout[Self], offset: int, whence: int = 0) -> int:
        self.__is_open()
        if whence < 0 or whence > 2:
            raise ValueError(f"invalid whence ({whence}, should be 0, 1 or 2)")
        if whence == 0 and offset < 0:
            raise ValueError(f"negative seek value {offset}")
        start = self.__memory.at().place if whence == 1 else len(self.__memory.at().made) if whence == 2 else 0
        self.__memory.at().place = max(start + offset, 0)
        return self.__memory.at().place

    @inner
    def __taken(self: inout[Self], end: int, size: int | None) -> bytes:
        start = self.__memory.at().place
        if start >= end:
            return b""
        stop = end if size is None or size < 0 else min(end, start + size)
        self.__memory.at().place = stop
        return bytes(bytes_new(self.__memory.at().made.seen().held, start, stop - start))

    def read(self: inout[Self], size: int | None = -1) -> bytes:
        self.__is_open()
        return self.__taken(len(self.__memory.at().made), size)

    def read1(self: inout[Self], size: int | None = -1) -> bytes:
        return self.read(size)

    def readline(self: inout[Self], size: int | None = -1) -> bytes:
        self.__is_open()
        long = len(self.__memory.at().made)
        if self.__memory.at().place >= long:
            return b""
        found = bytes_first(self.__memory.at().made.seen().held, "\n", self.__memory.at().place, long)
        return self.__taken(long if found < 0 else found + 1, size)

    def readlines(self: inout[Self], hint: int | None = -1) -> list[bytes]:
        lines: list[bytes] = []
        size = 0
        while hint is None or hint <= 0 or size < hint:
            line = self.readline()
            if len(line) == 0:
                break
            size += len(line)
            lines.append(line)
        return lines

    def write(self: inout[Self], data: bytes | bytearray) -> int:
        self.__is_open()
        part = bytes_seen(data)
        self.__memory.at().put(part)
        return len(part)

    def truncate(self: inout[Self], size: int | None = None) -> int:
        self.__is_open()
        long = self.__memory.at().place if size is None else size
        if long < 0:
            raise ValueError(f"negative size value {long}")
        if long < len(self.__memory.at().made):
            del self.__memory.at().made[long:]
        return long


def TextIOWrapper(
    buffer: BinaryIO,
    encoding: str | None = None,
    errors: str | None = None,
    newline: str | None = None,
    line_buffering: bool = False,
    write_through: bool = False,
) -> TextIO:
    if newline not in (None, "", "\n", "\r", "\r\n"):
        raise ValueError(f"illegal newline value: {newline}")
    name = "UTF-8" if encoding is None else encoding
    how = "strict" if errors is None else errors
    mode = "r" if buffer.readable() else "w"
    return TextIO(buffer.stream(), mode, name, how, newline, line_buffering or write_through)
