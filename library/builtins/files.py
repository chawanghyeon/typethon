from collections.abc import Iterable
from typing import Protocol, Self

from typethon import inout, own

__all__ = ["input", "open"]

CHUNK = 8192
CLOSED = "I/O operation on closed file"


def file_open(path: str, how: str) -> int: ...


def file_check(file: int) -> int: ...


def file_read(file: int, into: str, at: int, room: int) -> int: ...


def file_write(file: int, data: str, at: int, count: int) -> int: ...


def file_seek(file: int, by: int, whence: int) -> int: ...


def file_rest(file: int) -> int: ...


def file_truncate(file: int, size: int) -> int: ...


def file_close(file: int) -> int: ...


def file_is_terminal(file: int) -> bool: ...


def path_remove(path: str) -> int: ...


def stdin_ask() -> None: ...


def stdin_take(into: str, most: int) -> int: ...


def stdin_back(data: str, at: int, count: int) -> None: ...


def stream_write(stream: int, sink: int, data: str) -> None: ...


def sink_new() -> int: ...


def sink_hold(sink: int, by: int) -> None: ...


def sink_now(stream: int) -> int: ...


def sink_put(stream: int, sink: int) -> None: ...


def sink_size(sink: int) -> int: ...


def sink_seen(sink: int) -> str: ...


def sink_clear(sink: int, is_shut: bool) -> None: ...


def sink_missed(sink: int) -> bool: ...


def stdout_by_line(is_on: bool) -> None: ...


class PathLike[T = str](Protocol):
    def __fspath__(self) -> T: ...


AnyPath = str | PathLike[str]


def fspath(path: AnyPath) -> str:
    return path if isinstance(path, str) else path.__fspath__()


class UnsupportedOperation(OSError, ValueError):
    pass


def done(count: int) -> int:
    if count < 0:
        raise os_error(-count, os_error_text(-count), None)
    return count


def file_opened(file: str | int, how: str) -> int:
    if isinstance(file, int):
        if file < 0:
            raise ValueError("negative file descriptor")
        return file if file_check(file) == 0 else done(file_check(file))
    if "\0" in file:
        raise ValueError("embedded null byte")
    found = file_open(file, how)
    if found < 0:
        raise os_error(-found, os_error_text(-found), file)
    return found


class OpenFile:
    def __init__(self, given: int | AnyPath | None, how: str, buffering: int, closes: bool) -> None:
        file = "" if given is None else given if isinstance(given, (int, str)) else given.__fspath__()
        self.file: int = -1 if given is None else file_opened(file, how)
        self.name: str = f"{file}"
        self.shown: str = f"{file!r}"
        self.reads: bool = "r" in how or "+" in how
        self.writes: bool = "r" not in how or "+" in how
        self.closes: bool = closes
        self.is_closed: bool = given is None
        self.ahead: bytes = b""
        self.at: int = 0
        self.out: bytearray = bytearray()
        self.room: int = 0 if buffering == 0 else max(buffering, CHUNK)
        self.is_standard: bool = False
        self.place: str = ""
        self.ends_later: bool = False
        self.sink: int = 0
        if "a" in how and not self.is_closed:
            file_seek(self.file, 0, 2)

    def __del__(self: inout[Self]) -> None:
        try:
            self.leave()
        except OSError:
            pass
        sink_hold(self.sink, -1)

    def pull(self: inout[Self], into: str, at: int, room: int) -> int:
        return file_read(self.file, into, at, room)

    def push(self: inout[Self], data: str, at: int, count: int) -> int:
        return file_write(self.file, data, at, count)

    def move(self: inout[Self], by: int, whence: int) -> int:
        return file_seek(self.file, by, whence)

    def rest(self: inout[Self]) -> int:
        return file_rest(self.file)

    def cut(self: inout[Self], size: int) -> int:
        return file_truncate(self.file, size)

    def end(self: inout[Self]) -> int:
        return file_close(self.file) if self.closes else 0

    def number(self) -> int:
        return self.file

    def can_move(self: inout[Self]) -> bool:
        return self.move(0, 1) >= 0

    def called(self: inout[Self], path: str, is_removed: bool, ends_at_close: bool) -> None:
        self.name = path
        self.shown = repr(path)
        self.place = path if is_removed else ""
        self.ends_later = not ends_at_close

    def remove(self: inout[Self]) -> None:
        place = self.place
        self.place = ""
        if place != "":
            path_remove(place)

    def leave(self: inout[Self]) -> None:
        try:
            self.close()
        finally:
            self.remove()

    def must_be_open(self, text: str) -> None:
        if self.is_closed:
            raise ValueError(text)

    def must_read(self, text: str) -> None:
        if not self.reads:
            raise UnsupportedOperation(text)

    def must_write(self, text: str) -> None:
        if not self.writes:
            raise UnsupportedOperation(text)

    def standard(self: inout[Self], name: str) -> None:
        self.is_standard = True
        self.name = name
        self.shown = repr(name)
        self.sink = sink_now(self.file)
        sink_hold(self.sink, 1)

    def sunk(self: inout[Self]) -> int:
        if self.sink == 0:
            self.sink = -self.file if self.is_standard else sink_new()
        return self.sink

    def pending(self) -> int:
        return 0 if self.sink <= 0 or self.is_standard else sink_size(self.sink)

    def drain(self: inout[Self]) -> None:
        if self.pending() > 0:
            text = sink_seen(self.sink)
            sink_clear(self.sink, False)
            self.write(text.encode())

    def give_back(self: inout[Self]) -> None:
        unread = len(self.ahead) - self.at
        if self.is_standard and unread > 0:
            stdin_back(self.ahead.held, self.at, unread)
            self.ahead = b""
            self.at = 0

    def flush(self: inout[Self]) -> None:
        self.send()
        if not self.is_standard:
            self.sync()

    def sync(self: inout[Self]) -> None:
        pass

    def send(self: inout[Self]) -> None:
        if self.is_standard:
            if self.file == 1 and self.sink <= 0:
                flush_output()
            return
        self.drain()
        sent = 0
        size = len(self.out)
        while sent < size:
            count = self.push(self.out.text, sent, size - sent)
            if count < 0:
                del self.out[:sent]
                done(count)
            sent += count
        self.out.size = 0

    def close(self: inout[Self]) -> None:
        if self.is_closed:
            return
        self.drain()
        if not self.is_standard:
            sink_clear(self.sink, True)
        self.is_closed = True
        self.ahead = b""
        try:
            self.send()
        finally:
            failed = self.end()
            if not self.ends_later:
                self.remove()
        done(failed)

    def forget(self: inout[Self]) -> None:
        unread = len(self.ahead) - self.at
        if unread > 0:
            done(self.move(-unread, 1))
        self.ahead = b""
        self.at = 0

    def write(self: inout[Self], data: bytes) -> None:
        if self.is_standard:
            stream_write(self.file, self.sink, data.held)
            return
        self.drain()
        self.forget()
        self.out.add_bytes(data)
        if len(self.out) >= self.room:
            self.send()

    def taken(self: inout[Self], count: int) -> bytes:
        part = self.ahead.cut(self.at, count)
        self.at += count
        return part

    def chunk(self: inout[Self], count: int) -> bytes:
        unread = len(self.ahead) - self.at
        if unread > 0:
            return self.taken(min(unread, count))
        if self.is_standard:
            stdin_ask()
        else:
            self.send()
        block = raw_text_new(count)
        size = done(stdin_take(block, count) if self.is_standard else self.pull(block, 0, count))
        return bytes(raw_text_end(block, size, size)) if size > 0 else b""

    def fill(self: inout[Self]) -> bool:
        if self.at == len(self.ahead):
            self.ahead = self.chunk(CHUNK)
            self.at = 0
        return len(self.ahead) > 0

    def all(self: inout[Self]) -> bytes:
        whole = bytearray()
        if self.is_standard:
            while self.fill():
                whole.add_bytes(self.taken(len(self.ahead)))
            return whole.seen()
        whole.add_bytes(self.taken(len(self.ahead) - self.at))
        self.send()
        whole.reserve(len(whole) + self.rest() + 1)
        while True:
            whole.reserve(len(whole) + 1)
            size = len(whole)
            count = done(self.pull(whole.text, size, whole.room - size))
            if count == 0:
                return whole.seen()
            whole.size = size + count

    def read(self: inout[Self], count: int) -> bytes:
        whole = bytearray()
        while len(whole) < count and self.fill():
            part = self.taken(min(count - len(whole), len(self.ahead) - self.at))
            self.give_back()
            if len(part) == count:
                return part
            whole.add_bytes(part)
        return whole.seen()

    def readline(self: inout[Self], limit: int) -> bytes:
        whole = bytearray()
        while (limit < 0 or len(whole) < limit) and self.fill():
            stop = len(self.ahead) if limit < 0 else min(len(self.ahead), self.at + limit - len(whole))
            found = bytes_first(self.ahead.held, "\n", self.at, stop)
            part = self.taken((stop if found < 0 else found + 1) - self.at)
            self.give_back()
            if found >= 0 and len(whole) == 0:
                return part
            whole.add_bytes(part)
            if found >= 0:
                break
        return whole.seen()

    def tell(self: inout[Self]) -> int:
        return done(self.move(0, 1)) - (len(self.ahead) - self.at) + len(self.out) + self.pending()

    def seek(self: inout[Self], by: int, whence: int) -> int:
        self.drain()
        self.send()
        ahead = self.ahead
        at = self.at
        here = self.move(0, 1) if len(ahead) > 0 and whence != 2 else -1
        place = by + (here - len(ahead) + at if whence == 1 else 0)
        if here >= 0 and here - len(ahead) <= place <= here:
            self.at = place - here + len(ahead)
            return place
        found = done(self.move(by + at - len(ahead) if whence == 1 else by, whence))
        self.ahead = b""
        self.at = 0
        return found

    def truncate(self: inout[Self], size: int | None) -> int:
        self.send()
        long = self.tell() if size is None else size
        done(self.cut(long))
        return long


class BinaryIO:
    def __init__(self, raw: own[OpenFile], mode: str) -> None:
        self.__cell: Cell[OpenFile] = cell(raw)
        self.__mode: str = mode

    @inner
    def stream(self) -> Cell[OpenFile]:
        return self.__cell

    def __repr__(self) -> str:
        raw = self.__cell.at()
        kind = "Random" if raw.reads and raw.writes else "Reader" if raw.reads else "Writer"
        return f"<_io.Buffered{kind} name={raw.shown}>"

    @property
    def name(self) -> str:
        return self.__cell.at().name

    @property
    def mode(self) -> str:
        made = next((letter for letter in "xa" if letter in self.__mode), "")
        if self.__cell.at().reads and self.__cell.at().writes:
            return f"{made}b+" if made != "" else "rb+"
        return f"{made}b" if made != "" else "rb" if self.__cell.at().reads else "wb"

    @property
    def closed(self) -> bool:
        return self.__cell.at().is_closed

    def __enter__(self) -> Self:
        self.__cell.at().must_be_open(f"{CLOSED}.")
        return self

    def __exit__(self: inout[Self], *exc: object) -> None:
        self.__cell.at().leave()

    def __iter__(self) -> Self:
        self.__cell.at().must_be_open(f"{CLOSED}.")
        return self

    def __next__(self: inout[Self]) -> bytes:
        line = self.readline()
        if len(line) == 0:
            raise StopIteration
        return line

    def close(self: inout[Self]) -> None:
        self.__cell.at().close()

    def flush(self: inout[Self]) -> None:
        self.__cell.at().must_be_open(f"{CLOSED}.")
        self.__cell.at().flush()

    def fileno(self) -> int:
        self.__cell.at().must_be_open(CLOSED)
        return self.__cell.at().number()

    def isatty(self) -> bool:
        return file_is_terminal(self.fileno())

    def readable(self) -> bool:
        if self.__cell.at().reads:
            self.__cell.at().must_be_open(CLOSED)
        return self.__cell.at().reads

    def writable(self) -> bool:
        if self.__cell.at().writes:
            self.__cell.at().must_be_open(CLOSED)
        return self.__cell.at().writes

    def seekable(self) -> bool:
        self.__cell.at().must_be_open(CLOSED)
        return self.__cell.at().can_move()

    def read(self: inout[Self], size: int | None = -1) -> bytes:
        self.__cell.at().must_read("read")
        if size is not None and size < -1:
            raise ValueError("read length must be non-negative or -1")
        self.__cell.at().must_be_open("read of closed file")
        return self.__cell.at().all() if size is None or size < 0 else self.__cell.at().read(size)

    def read1(self: inout[Self], size: int = -1) -> bytes:
        self.__cell.at().must_read("read1")
        self.__cell.at().must_be_open("read of closed file")
        return b"" if size == 0 else self.__cell.at().chunk(CHUNK if size < 0 else size)

    def readinto(self: inout[Self], buffer: inout[bytearray]) -> int:
        part = self.read(len(buffer))
        buffer.replace_part(0, len(part), part)
        return len(part)

    def readline(self: inout[Self], size: int | None = -1) -> bytes:
        self.__cell.at().must_read("read")
        self.__cell.at().must_be_open("readline of closed file")
        return self.__cell.at().readline(-1 if size is None else size)

    def readlines(self: inout[Self], hint: int | None = -1) -> list[bytes]:
        lines: list[bytes] = []
        size = 0
        while hint is None or hint <= 0 or size <= hint:
            line = self.readline()
            if len(line) == 0:
                break
            size += len(line)
            lines.append(line)
        return lines

    def write(self: inout[Self], data: bytes | bytearray) -> int:
        self.__cell.at().must_write("write")
        self.__cell.at().must_be_open("write to closed file")
        part = bytes_seen(data)
        self.__cell.at().write(part)
        return len(part)

    def writelines(self: inout[Self], lines: Iterable[bytes]) -> None:
        if self.closed:
            raise ValueError(f"{CLOSED}.")
        for line in lines:
            self.write(line)

    def tell(self) -> int:
        self.__cell.at().must_be_open(CLOSED)
        return self.__cell.at().tell()

    def seek(self: inout[Self], offset: int, whence: int = 0) -> int:
        if whence < 0 or whence > 2:
            raise ValueError(f"whence value {whence} unsupported")
        self.__cell.at().must_be_open("seek of closed file")
        return self.__cell.at().seek(offset, whence)

    def truncate(self: inout[Self], size: int | None = None) -> int:
        self.__cell.at().must_write("truncate")
        self.__cell.at().must_be_open("truncate of closed file")
        return self.__cell.at().truncate(size)


def tail_start(data: bytes) -> int:
    size = len(data)
    for back in range(1, min(size, 3) + 1):
        byte = data[size - back]
        if byte < 128:
            break
        if byte >= 192:
            at = size - back
            return at if utf8_good(data.held, at) == at and utf8_wrong(data.held, at) == 0 else size
    return size


class TextIO:
    def __init__(
        self, stream: Cell[OpenFile], mode: str, encoding: str, errors: str, newline: str | None, by_line: bool
    ) -> None:
        self.__cell: Cell[OpenFile] = stream
        self.__mode: str = mode
        self.__encoding: str = encoding
        self.__errors: str = errors
        self.__line_buffering: bool = by_line
        codec = codec_of(encoding)
        raw = self.__cell.at()
        self.__marks: Marked = Marked(codec, mark_size(codec) == 0 or not raw.can_move() or raw.tell() == 0)
        self.__newline: str | None = newline
        self.__chunk: bytes = b""
        self.__tail: bytes = b""
        self.__text: str = ""
        self.__at: int = 0
        self.__is_plain: bool = True
        self.__tells: bool = True

    def __repr__(self) -> str:
        return f"<_io.TextIOWrapper name={self.__cell.at().shown} mode={self.__mode!r} encoding={self.__encoding!r}>"

    @property
    def name(self) -> str:
        return self.__cell.at().name

    @property
    def mode(self) -> str:
        return self.__mode

    @property
    def encoding(self) -> str:
        return self.__encoding

    @property
    def buffer(self) -> BinaryIO:
        raw = self.__cell.at()
        if not raw.is_standard:
            raise UnsupportedOperation("a text file has no `buffer` here: open it in binary mode")
        return BinaryIO(standard_file(raw.file), "rb" if raw.reads else "wb")

    def reconfigure(
        self: inout[Self],
        *,
        encoding: str | None = None,
        errors: str | None = None,
        newline: str | None = None,
        line_buffering: bool | None = None,
        write_through: bool | None = None,
    ) -> None:
        if encoding is not None:
            self.__encoding = encoding
            self.__marks = Marked(codec_of(encoding), True)
            if self.__cell.at().is_standard and self.__marks.codec != 0:
                raise UnsupportedOperation("a standard stream is always UTF-8")
        if errors is not None:
            self.__errors = errors
        if newline is not None:
            self.__newline = newline
        if line_buffering is not None:
            self.__line_buffering = line_buffering
            if self.__cell.at().is_standard and self.__cell.at().file == 1:
                stdout_by_line(line_buffering)

    @property
    def errors(self) -> str:
        return self.__errors

    @property
    def line_buffering(self) -> bool:
        return self.__line_buffering

    @property
    def closed(self) -> bool:
        return self.__cell.at().is_closed

    @inner
    def __is_open(self) -> None:
        self.__cell.at().must_be_open(f"{CLOSED}.")

    def __enter__(self) -> Self:
        self.__is_open()
        return self

    def __exit__(self: inout[Self], *exc: object) -> None:
        self.__cell.at().leave()

    def __iter__(self) -> Self:
        self.__is_open()
        return self

    def __next__(self: inout[Self]) -> str:
        self.__tells = False
        line = self.readline()
        if line == "":
            self.__tells = True
            raise StopIteration
        return line

    def close(self: inout[Self]) -> None:
        self.__cell.at().close()

    def flush(self: inout[Self]) -> None:
        self.__is_open()
        self.__cell.at().flush()

    def fileno(self) -> int:
        self.__cell.at().must_be_open(CLOSED)
        return self.__cell.at().number()

    def isatty(self) -> bool:
        return file_is_terminal(self.fileno())

    def readable(self) -> bool:
        if self.__cell.at().reads:
            self.__cell.at().must_be_open(CLOSED)
        return self.__cell.at().reads

    def writable(self) -> bool:
        if self.__cell.at().writes:
            self.__cell.at().must_be_open(CLOSED)
        return self.__cell.at().writes

    def seekable(self) -> bool:
        self.__cell.at().must_be_open(CLOSED)
        return self.__cell.at().can_move()

    @inner
    def sunk(self: inout[Self]) -> int:
        self.__is_open()
        self.__cell.at().must_write("not writable")
        if self.__marks.codec != 0 or self.__newline not in (None, "", "\n"):
            raise UnsupportedOperation("only a UTF-8 file with plain newlines takes what is printed")
        return self.__cell.at().sunk()

    @inner
    def printed(self) -> int:
        return self.__cell.at().sink if self.__cell.at().pending() > 0 else 0

    @inner
    def shut(self) -> None:
        sink_clear(self.__cell.at().sink, True)

    @inner
    def sinks(self: inout[Self]) -> int:
        return self.__cell.at().sunk()

    @inner
    def __can_read(self) -> None:
        self.__is_open()
        self.__cell.at().must_read("not readable")

    @inner
    def __take(self: inout[Self], new: bytes, is_last: bool) -> None:
        data = self.__tail + new if len(self.__tail) > 0 else new
        end = len(data)
        newline = self.__newline
        joins = newline is None or newline == "" or newline == "\r\n"
        skipped = self.__marks.skips(data, is_last)
        if skipped < 0:
            self.__tail = data
            return
        if skipped > 0:
            data = data.cut(skipped, end - skipped)
            end -= skipped
        codec = self.__marks.now
        if not is_last:
            end = whole_part(data, codec, joins)
        self.__chunk = data.cut(0, end)
        self.__tail = data.cut(end, len(data) - end)
        is_ascii = codec == 0 and self.__chunk.isascii()
        text = self.__chunk.held if is_ascii else self.__chunk.decoded_as(codec, self.__errors, len(self.__tail) > 0)
        self.__is_plain = not is_wide(codec) and raw_text_bytes(text) == end and self.__errors == "strict"
        if newline is None and "\r" in text:
            text = text.replace("\r\n", "\n").replace("\r", "\n")
            self.__is_plain = False
        self.__text = text
        self.__at = 0

    @inner
    def __fill(self: inout[Self]) -> bool:
        while self.__at == raw_text_bytes(self.__text):
            new = self.__cell.at().chunk(CHUNK)
            is_last = len(new) == 0
            if is_last and len(self.__tail) == 0:
                return False
            self.__take(new, is_last)
            if is_last:
                return self.__text != ""
        return True

    @inner
    def __taken(self: inout[Self], end: int) -> str:
        start = self.__at
        self.__at = end
        if start == 0 and end == raw_text_bytes(self.__text):
            return self.__text
        return text_cut(self.__text, start, end)

    def read(self: inout[Self], size: int | None = -1) -> str:
        self.__can_read()
        if size is None or size < 0:
            first = self.__taken(raw_text_bytes(self.__text))
            self.__take(self.__cell.at().all(), True)
            return first + self.__taken(raw_text_bytes(self.__text))
        part = self.__letters(size, None)
        self.__give_back()
        return part

    @inner
    def __letters(self: inout[Self], count: int, newline: str | None) -> str:
        maker = TextMaker()
        left = count
        while left != 0 and self.__fill():
            end = raw_text_bytes(self.__text)
            stop = -1 if newline is None else newline_end(self.__text, self.__at, newline)
            if stop > 0:
                end = stop
            if left > 0:
                letters = raw_text_letters(self.__text) == raw_text_bytes(self.__text)
                place = min(end, self.__at + left) if letters else letters_on(self.__text, self.__at, left, end)
                left -= place - self.__at if letters else letters_in(self.__text, self.__at, place)
                stop = stop if place == end else -1
                end = place
            part = self.__taken(end)
            if stop > 0 and maker.size == 0:
                return part
            maker.add(part)
            if stop > 0:
                break
        return maker.done()

    @inner
    def __give_back(self: inout[Self]) -> None:
        if not self.__cell.at().is_standard:
            return
        rest = self.__taken(raw_text_bytes(self.__text))
        left = str_encode(rest, self.__encoding, self.__errors) + self.__tail
        if len(left) > 0:
            stdin_back(left.held, 0, len(left))
        self.__forget()

    def readline(self: inout[Self], size: int | None = -1) -> str:
        self.__can_read()
        newline = self.__newline
        is_whole = newline is None and (size is None or size < 0) and not self.__cell.at().is_standard
        stop = newline_end(self.__text, self.__at, "\n") if is_whole else -1
        if stop > 0:
            return self.__taken(stop)
        line = self.__letters(-1 if size is None or size < 0 else size, "\n" if newline is None else newline)
        self.__give_back()
        return line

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
    def __forget(self: inout[Self]) -> None:
        self.__chunk = b""
        self.__tail = b""
        self.__text = ""
        self.__at = 0

    def write(self: inout[Self], text: str) -> int:
        self.__is_open()
        self.__cell.at().must_write("not writable")
        newline = self.__newline
        sent = text if newline is None or newline == "" or newline == "\n" else text.replace("\n", newline)
        self.__cell.at().write(self.__marks.encoded(sent, self.__errors))
        self.__forget()
        if self.__line_buffering and ("\n" in text or "\r" in text):
            self.__cell.at().flush()
        return len(text)

    def writelines(self: inout[Self], lines: Iterable[str]) -> None:
        if self.closed:
            raise ValueError(f"{CLOSED}.")
        for line in lines:
            self.write(line)

    def tell(self) -> int:
        self.__is_open()
        if not self.__tells:
            raise OSError("telling position disabled by next() call")
        after = self.__cell.at().tell() - len(self.__tail)
        if self.__at == raw_text_bytes(self.__text):
            return after
        return after - len(self.__chunk) + self.__raw_place()

    @inner
    def __raw_place(self) -> int:
        if self.__is_plain:
            return self.__at
        chunk = self.__chunk
        codec = self.__marks.now
        unit = unit_size(codec)
        at = 0
        made = 0
        while made < self.__at:
            size = letter_room(chunk, at, codec)
            is_return = size == unit and unit_at(chunk, at, codec) == 13
            if is_return and self.__newline is None and at + 2 * unit <= len(chunk):
                size += unit if unit_at(chunk, at + unit, codec) == 10 else 0
            part = chunk.cut(at, size).decoded_as(codec, self.__errors)
            made += 1 if is_return else raw_text_bytes(part)
            at += size
        return at

    def seek(self: inout[Self], cookie: int, whence: int = 0) -> int:
        self.__is_open()
        if whence < 0 or whence > 2:
            raise ValueError(f"invalid whence ({whence}, should be 0, 1 or 2)")
        if whence > 0 and cookie != 0:
            raise UnsupportedOperation(f"can't do nonzero {'cur' if whence == 1 else 'end'}-relative seeks")
        if cookie < 0:
            raise ValueError(f"negative seek position {cookie}")
        place = self.tell() if whence == 1 else cookie
        self.__forget()
        if whence == 0 and cookie == 0:
            self.__marks.restart()
        elif whence == 0:
            self.__marks.go_on()
        return self.__cell.at().seek(place, 2 if whence == 2 else 0)

    def truncate(self: inout[Self], size: int | None = None) -> int:
        self.__is_open()
        self.__cell.at().must_write("truncate")
        return self.__cell.at().truncate(size)


def letter_size(data: bytes, at: int) -> int:
    first = data[at]
    size = min(2 if first < 224 else 3 if first < 240 else 4, len(data) - at)
    part = data.cut(at, size)
    if utf8_good(part.held, 0) == size:
        return size
    wrong = utf8_wrong(part.held, 0)
    return wrong if wrong > 0 else size


def letters_on(text: str, start: int, count: int, end: int) -> int:
    at = start
    left = count
    while at < end and left > 0:
        at += 1
        while at < end and raw_text_byte(text, at) & 192 == 128:
            at += 1
        left -= 1
    return at


def letters_in(text: str, start: int, end: int) -> int:
    count = 0
    for at in range(start, end):
        if raw_text_byte(text, at) & 192 != 128:
            count += 1
    return count


def text_cut(text: str, start: int, end: int) -> str:
    size = end - start
    if size <= 0 or raw_text_letters(text) != raw_text_bytes(text):
        return bytes_text(text, start, end)
    made = raw_text_new(size)
    raw_text_fill(made, 0, text, start, size)
    return raw_text_end(made, size, size)


def newline_end(text: str, start: int, newline: str) -> int:
    size = raw_text_bytes(text)
    wanted = "\n" if newline == "" else newline
    found = bytes_first(text, wanted, start, size)
    end = found + raw_text_bytes(wanted) if found >= 0 else -1
    if newline != "":
        return end
    lone = bytes_first(text, "\r", start, size if found < 0 else found)
    if lone < 0:
        return end
    return lone + 2 if lone + 1 == found else lone + 1


def open(
    file: int | AnyPath,
    mode: str = "r",
    buffering: int = -1,
    encoding: str | None = None,
    errors: str | None = None,
    newline: str | None = None,
    closefd: bool = True,
) -> TextIO:
    must_be_text(buffering, newline)
    if encoding is not None and "\0" in encoding:
        raise ValueError("embedded null character")
    return text_of_file(OpenFile(file, mode, buffering, closefd), mode, buffering, encoding, errors, newline)


def must_be_text(buffering: int, newline: str | None) -> None:
    if newline not in (None, "", "\n", "\r", "\r\n"):
        raise ValueError(f"illegal newline value: {newline}")
    if buffering == 0:
        raise ValueError("can't have unbuffered text I/O")


def text_of_file(
    raw: own[OpenFile], mode: str, buffering: int, encoding: str | None, errors: str | None, newline: str | None
) -> TextIO:
    name = "UTF-8" if encoding is None else encoding
    by_line = buffering == 1 or buffering < 0 and file_is_terminal(raw.file)
    return TextIO(cell(raw), mode, name, "strict" if errors is None else errors, newline, by_line)


def standard_file(number: int) -> OpenFile:
    raw = OpenFile(number, "rw"[min(number, 1)], -1, False)
    raw.standard("<stdin>" if number == 0 else "<stdout>" if number == 1 else "<stderr>")
    return raw


def standard_stream(number: int) -> TextIO:
    how = "backslashreplace" if number == 2 else "strict"
    return TextIO(cell(standard_file(number)), "r" if number == 0 else "w", "utf-8", how, None, number == 2)


def input(prompt: str = "", /) -> str:
    write_str(prompt)
    flush_output()
    line = standard_stream(0).readline()
    if line == "":
        raise EOFError("EOF when reading a line")
    return line.removesuffix("\n")


def open__bytes(file: int | AnyPath, mode: str, buffering: int = -1, closefd: bool = True) -> BinaryIO:
    if buffering == 1:
        return BinaryIO(OpenFile(file, mode, -1, closefd), mode)
    return BinaryIO(OpenFile(file, mode, buffering, closefd), mode)
