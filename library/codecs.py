from collections.abc import Iterable
from typing import Self

from typethon import inout, own

__all__ = [
    "BOM",
    "BOM32_BE",
    "BOM32_LE",
    "BOM64_BE",
    "BOM64_LE",
    "BOM_BE",
    "BOM_LE",
    "BOM_UTF16",
    "BOM_UTF16_BE",
    "BOM_UTF16_LE",
    "BOM_UTF32",
    "BOM_UTF32_BE",
    "BOM_UTF32_LE",
    "BOM_UTF8",
    "CodecInfo",
    "IncrementalDecoder",
    "IncrementalEncoder",
    "StreamReaderWriter",
    "decode",
    "encode",
    "getincrementaldecoder",
    "getincrementalencoder",
    "lookup",
    "open",
]

__lacks__ = {
    "EncodedFile": "read the file with one encoding and write it with the other",
    "StreamReader": "write `open(path, encoding=...)`, which decodes as it reads",
    "StreamWriter": "write `open(path, 'w', encoding=...)`, which encodes as it writes",
    "getdecoder": "write `data.decode(encoding)`",
    "getencoder": "write `text.encode(encoding)`",
    "getreader": "write `io.TextIOWrapper(file, encoding=...)`",
    "getwriter": "write `io.TextIOWrapper(file, encoding=...)`",
    "iterdecode": "call `decode` of a decoder that `codecs.getincrementaldecoder` gives for each part",
    "iterencode": "call `encode` of an encoder that `codecs.getincrementalencoder` gives for each part",
    "register": "a program has the encodings of typethon; write a function that encodes the text",
    "register_error": "write a function that replaces the letters before the text is encoded",
}

BOM_UTF8 = b"\xef\xbb\xbf"
BOM_UTF16_LE = b"\xff\xfe"
BOM_UTF16_BE = b"\xfe\xff"
BOM_UTF32_LE = b"\xff\xfe\x00\x00"
BOM_UTF32_BE = b"\x00\x00\xfe\xff"
BOM_UTF16 = BOM_UTF16_LE
BOM_UTF32 = BOM_UTF32_LE
BOM_LE = BOM_UTF16_LE
BOM_BE = BOM_UTF16_BE
BOM = BOM_UTF16
BOM32_LE = BOM_UTF16_LE
BOM32_BE = BOM_UTF16_BE
BOM64_LE = BOM_UTF32_LE
BOM64_BE = BOM_UTF32_BE


class CodecInfo:
    name: str

    def __init__(self, name: str) -> None:
        self.name = name


def lookup(encoding: str) -> CodecInfo:
    return CodecInfo(codec_shown(codec_of(encoding)))


def encode(obj: str, encoding: str = "utf-8", errors: str = "strict") -> bytes:
    return str_encode(obj, encoding, errors)


def decode(obj: bytes, encoding: str = "utf-8", errors: str = "strict") -> str:
    return obj.decode(encoding, errors)


class IncrementalDecoder:
    errors: str

    def __init__(self, codec: int, errors: str) -> None:
        self.errors = errors
        self.__marks: Marked = Marked(codec, True)
        self.__kept: bytes = b""

    def decode(self: inout[Self], input: bytes, final: bool = False) -> str:
        data = self.__kept + input
        skipped = self.__marks.skips(data, final)
        if skipped < 0:
            self.__kept = data
            return ""
        codec = self.__marks.now
        data = data[skipped:]
        size = len(data) if final else whole_part(data, codec, False)
        text = data[:size].decoded_as(codec, self.errors, size < len(data))
        self.__kept = data[size:]
        return text

    def reset(self: inout[Self]) -> None:
        self.__kept = b""
        self.__marks.restart()

    def getstate(self) -> tuple[bytes, int]:
        return self.__kept, 0

    def setstate(self: inout[Self], state: tuple[bytes, int]) -> None:
        self.__kept = state[0]


class IncrementalEncoder:
    errors: str

    def __init__(self, codec: int, errors: str) -> None:
        self.errors = errors
        self.__marks: Marked = Marked(codec, True)

    def encode(self: inout[Self], input: str, final: bool = False) -> bytes:
        return self.__marks.encoded(input, self.errors)

    def reset(self: inout[Self]) -> None:
        self.__marks.restart()


class DecoderOf:
    def __init__(self, codec: int) -> None:
        self.codec: int = codec

    def __call__(self, errors: str = "strict") -> IncrementalDecoder:
        return IncrementalDecoder(self.codec, errors)


class EncoderOf:
    def __init__(self, codec: int) -> None:
        self.codec: int = codec

    def __call__(self, errors: str = "strict") -> IncrementalEncoder:
        return IncrementalEncoder(self.codec, errors)


def getincrementaldecoder(encoding: str) -> DecoderOf:
    return DecoderOf(codec_of(encoding))


def getincrementalencoder(encoding: str) -> EncoderOf:
    return EncoderOf(codec_of(encoding))


class StreamReaderWriter:
    encoding: str
    errors: str

    def __init__(self, stream: own[OpenFile], encoding: str, errors: str) -> None:
        self.encoding = encoding
        self.errors = errors
        codec = codec_of(encoding)
        self.__file: OpenFile = stream
        self.__decoder: IncrementalDecoder = IncrementalDecoder(codec, errors)
        self.__encoder: IncrementalEncoder = IncrementalEncoder(codec, errors)
        self.__text: str = ""
        self.__at: int = 0
        self.__lines: list[str] = []
        self.__line: int = 0

    def __enter__(self) -> Self:
        return self

    def __exit__(self: inout[Self], *exc: object) -> None:
        self.__file.close()

    def close(self: inout[Self]) -> None:
        self.__file.close()

    def flush(self: inout[Self]) -> None:
        self.__file.flush()

    @property
    def closed(self) -> bool:
        return self.__file.is_closed

    def reset(self: inout[Self]) -> None:
        self.__decoder.reset()
        self.__encoder.reset()
        self.__forget()

    @inner
    def __forget(self: inout[Self]) -> None:
        self.__text = ""
        self.__at = 0
        self.__lines = []
        self.__line = 0

    def seek(self: inout[Self], offset: int, whence: int = 0) -> None:
        self.__file.must_be_open("seek of closed file")
        self.__file.seek(offset, whence)
        self.reset()

    def tell(self) -> int:
        return self.__file.tell()

    @inner
    def __load(self: inout[Self]) -> None:
        self.__file.must_be_open("read of closed file")
        self.__file.must_read("read")
        ahead = self.__text[self.__at :] + "".join(self.__lines[self.__line :])
        text = self.__decoder.decode(self.__file.all())
        self.__forget()
        self.__text = ahead + text

    def read(self: inout[Self], size: int = -1) -> str:
        if size < 0 or self.__line < len(self.__lines) or self.__at + size > len(self.__text):
            self.__load()
        end = len(self.__text) if size < 0 else min(len(self.__text), self.__at + size)
        out = self.__text[self.__at : end]
        self.__at = end
        return out

    def readline(self: inout[Self]) -> str:
        if self.__line == len(self.__lines):
            self.__load()
            self.__lines = self.__text.splitlines(keepends=True)
            self.__text = ""
        if self.__line == len(self.__lines):
            return ""
        self.__line += 1
        return self.__lines[self.__line - 1]

    def readlines(self: inout[Self]) -> list[str]:
        return self.read().splitlines(keepends=True)

    def __iter__(self) -> Self:
        return self

    def __next__(self: inout[Self]) -> str:
        line = self.readline()
        if line == "":
            raise StopIteration
        return line

    def write(self: inout[Self], data: str) -> None:
        self.__file.must_be_open("write to closed file")
        self.__file.must_write("write")
        self.__file.write(self.__encoder.encode(data))

    def writelines(self: inout[Self], lines: Iterable[str]) -> None:
        for line in lines:
            self.write(line)


def open(filename: AnyPath, mode: str = "r", encoding: str | None = None, errors: str = "strict", buffering: int = -1) -> StreamReaderWriter:
    if encoding is None:
        raise ValueError("`codecs.open` needs an encoding here: write `open(path, mode)` without one")
    how = mode if "b" in mode else mode + "b"
    return StreamReaderWriter(OpenFile(filename, how, buffering, True), encoding, errors)
