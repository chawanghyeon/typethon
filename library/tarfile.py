from collections.abc import Callable, Iterator
from typing import Self

from _real import real_path
from gzip import GzipFile
from _system import owner_name, owner_number
from os import chmod, chown, fspath, geteuid, listdir, lstat, major, makedev, makedirs, minor, mkdir, mkfifo, mknod, path, readlink, stat, symlink, unlink, utime
from os import link as link_to
from stat import filemode
from time import localtime
from typethon import borrow, inout, own
from zlib import error as zlib_error

__all__ = [
    "AREGTYPE",
    "AbsoluteLinkError",
    "AbsolutePathError",
    "BLKTYPE",
    "BLOCKSIZE",
    "CHRTYPE",
    "CONTTYPE",
    "CompressionError",
    "DEFAULT_FORMAT",
    "DIRTYPE",
    "ENCODING",
    "ExtractError",
    "FIFOTYPE",
    "FilterError",
    "GNUTYPE_LONGLINK",
    "GNUTYPE_LONGNAME",
    "GNUTYPE_SPARSE",
    "GNU_FORMAT",
    "HeaderError",
    "LNKTYPE",
    "LinkFallbackError",
    "LinkOutsideDestinationError",
    "OutsideDestinationError",
    "PAX_FORMAT",
    "RECORDSIZE",
    "REGTYPE",
    "ReadError",
    "SYMTYPE",
    "SpecialFileError",
    "StreamError",
    "TarError",
    "TarFile",
    "TarInfo",
    "USTAR_FORMAT",
    "XGLTYPE",
    "XHDTYPE",
    "data_filter",
    "fully_trusted_filter",
    "is_tarfile",
    "open",
    "tar_filter",
]

BLOCKSIZE = 512
RECORDSIZE = 10240
USTAR_FORMAT = 0
GNU_FORMAT = 1
PAX_FORMAT = 2
DEFAULT_FORMAT = 2
ENCODING = "utf-8"
REGTYPE = b"0"
AREGTYPE = b"\0"
LNKTYPE = b"1"
SYMTYPE = b"2"
CHRTYPE = b"3"
BLKTYPE = b"4"
DIRTYPE = b"5"
FIFOTYPE = b"6"
CONTTYPE = b"7"
GNUTYPE_LONGNAME = b"L"
GNUTYPE_LONGLINK = b"K"
GNUTYPE_SPARSE = b"S"
XHDTYPE = b"x"
XGLTYPE = b"g"
SOLARIS_XHDTYPE = b"X"
BLOCK = 65536
DEEPEST = 900
POSIX_MAGIC = b"ustar\x0000"
GNU_MAGIC = b"ustar  \0"
PAX_TIMES = ("atime", "ctime", "mtime")


class TarError(Exception):
    pass


class ExtractError(TarError):
    pass


class ReadError(TarError):
    pass


class CompressionError(TarError):
    pass


class StreamError(TarError):
    pass


class HeaderError(TarError):
    pass


class EmptyHeaderError(HeaderError):
    pass


class TruncatedHeaderError(HeaderError):
    pass


class EOFHeaderError(HeaderError):
    pass


class InvalidHeaderError(HeaderError):
    pass


class SubsequentHeaderError(HeaderError):
    pass


class Entry:
    def __init__(self, name: str) -> None:
        self.name: str = name
        self.mode: int = 0o644
        self.uid: int = 0
        self.gid: int = 0
        self.size: int = 0
        self.mtime: int | float = 0
        self.chksum: int = 0
        self.type: bytes = REGTYPE
        self.linkname: str = ""
        self.uname: str = ""
        self.gname: str = ""
        self.devmajor: int = 0
        self.devminor: int = 0
        self.offset: int = 0
        self.offset_data: int = 0
        self.pax_headers: dict[str, str] = {}
        self.spans: list[tuple[int, int]] = []
        self.is_sparse: bool = False
        self.has_mode: bool = True
        self.has_owner: bool = True

    def copy(self) -> "Entry":
        made = Entry(self.name)
        made.mode = self.mode
        made.uid = self.uid
        made.gid = self.gid
        made.size = self.size
        made.mtime = self.mtime
        made.chksum = self.chksum
        made.type = self.type
        made.linkname = self.linkname
        made.uname = self.uname
        made.gname = self.gname
        made.devmajor = self.devmajor
        made.devminor = self.devminor
        made.offset = self.offset
        made.offset_data = self.offset_data
        made.pax_headers = self.pax_headers.copy()
        made.spans = self.spans.copy()
        made.is_sparse = self.is_sparse
        made.has_mode = self.has_mode
        made.has_owner = self.has_owner
        return made

    def is_known(self) -> bool:
        return self.type in (b"0", b"\0", b"1", b"2", b"3", b"4", b"5", b"6", b"7", b"L", b"K", b"S")

    def has_data(self) -> bool:
        return self.type in (b"0", b"\0", b"7", b"S") or not self.is_known()


@handle
class TarInfo:
    def __init__(self, name: str = "") -> None:
        self.__held: Cell[Entry] = cell(Entry(name))

    @inner
    def about(self) -> borrow[Entry]:
        return self.__held.at()

    @inner
    def twin(self) -> "TarInfo":
        made = TarInfo()
        made.__held = cell(self.about().copy())
        return made

    def __repr__(self) -> str:
        return f"<TarInfo {self.name!r} at {self.__held.spot!r}>"

    def isreg(self) -> bool:
        return self.type in (REGTYPE, AREGTYPE, CONTTYPE, GNUTYPE_SPARSE)

    def isfile(self) -> bool:
        return self.isreg()

    def isdir(self) -> bool:
        return self.type == DIRTYPE

    def issym(self) -> bool:
        return self.type == SYMTYPE

    def islnk(self) -> bool:
        return self.type == LNKTYPE

    def ischr(self) -> bool:
        return self.type == CHRTYPE

    def isblk(self) -> bool:
        return self.type == BLKTYPE

    def isfifo(self) -> bool:
        return self.type == FIFOTYPE

    def issparse(self) -> bool:
        return self.about().is_sparse

    def isdev(self) -> bool:
        return self.type in (CHRTYPE, BLKTYPE, FIFOTYPE)

    def replace(
        self,
        *,
        name: str | None = None,
        mtime: int | float | None = None,
        mode: int | None = None,
        linkname: str | None = None,
        uid: int | None = None,
        gid: int | None = None,
        uname: str | None = None,
        gname: str | None = None,
        deep: bool = True,
    ) -> "TarInfo":
        made = self.twin()
        entry = made.about()
        entry.name = entry.name if name is None else name
        entry.mtime = entry.mtime if mtime is None else mtime
        entry.mode = entry.mode if mode is None else mode
        entry.linkname = entry.linkname if linkname is None else linkname
        entry.uid = entry.uid if uid is None else uid
        entry.gid = entry.gid if gid is None else gid
        entry.uname = entry.uname if uname is None else uname
        entry.gname = entry.gname if gname is None else gname
        return made

    def tobuf(self, format: int = DEFAULT_FORMAT, encoding: str = ENCODING, errors: str = "surrogateescape") -> bytes:
        return header_of(self.about(), format, encoding, errors)

    @property
    def name(self) -> str:
        return self.__held.at().name

    @name.setter
    def name(self, value: str) -> None:
        self.__held.at().name = value

    @property
    def size(self) -> int:
        return self.__held.at().size

    @size.setter
    def size(self, value: int) -> None:
        self.__held.at().size = value

    @property
    def mtime(self) -> int | float:
        return self.__held.at().mtime

    @mtime.setter
    def mtime(self, value: int | float) -> None:
        self.__held.at().mtime = value

    @property
    def mode(self) -> int:
        return self.__held.at().mode

    @mode.setter
    def mode(self, value: int) -> None:
        self.__held.at().mode = value

    @property
    def type(self) -> bytes:
        return self.__held.at().type

    @type.setter
    def type(self, value: bytes) -> None:
        self.__held.at().type = value

    @property
    def linkname(self) -> str:
        return self.__held.at().linkname

    @linkname.setter
    def linkname(self, value: str) -> None:
        self.__held.at().linkname = value

    @property
    def uid(self) -> int:
        return self.__held.at().uid

    @uid.setter
    def uid(self, value: int) -> None:
        self.__held.at().uid = value

    @property
    def gid(self) -> int:
        return self.__held.at().gid

    @gid.setter
    def gid(self, value: int) -> None:
        self.__held.at().gid = value

    @property
    def uname(self) -> str:
        return self.__held.at().uname

    @uname.setter
    def uname(self, value: str) -> None:
        self.__held.at().uname = value

    @property
    def gname(self) -> str:
        return self.__held.at().gname

    @gname.setter
    def gname(self, value: str) -> None:
        self.__held.at().gname = value

    @property
    def chksum(self) -> int:
        return self.__held.at().chksum

    @chksum.setter
    def chksum(self, value: int) -> None:
        self.__held.at().chksum = value

    @property
    def devmajor(self) -> int:
        return self.__held.at().devmajor

    @devmajor.setter
    def devmajor(self, value: int) -> None:
        self.__held.at().devmajor = value

    @property
    def devminor(self) -> int:
        return self.__held.at().devminor

    @devminor.setter
    def devminor(self, value: int) -> None:
        self.__held.at().devminor = value

    @property
    def offset(self) -> int:
        return self.__held.at().offset

    @offset.setter
    def offset(self, value: int) -> None:
        self.__held.at().offset = value

    @property
    def offset_data(self) -> int:
        return self.__held.at().offset_data

    @offset_data.setter
    def offset_data(self, value: int) -> None:
        self.__held.at().offset_data = value

    @property
    def pax_headers(self) -> dict[str, str]:
        return self.__held.at().pax_headers.copy()

    @pax_headers.setter
    def pax_headers(self, value: dict[str, str]) -> None:
        self.__held.at().pax_headers = value.copy()

    @property
    def path(self) -> str:
        return self.__held.at().name

    @path.setter
    def path(self, value: str) -> None:
        self.__held.at().name = value

    @property
    def linkpath(self) -> str:
        return self.__held.at().linkname

    @linkpath.setter
    def linkpath(self, value: str) -> None:
        self.__held.at().linkname = value


class FilterError(TarError):
    pass


class AbsolutePathError(FilterError):
    def __init__(self, tarinfo: TarInfo) -> None:
        self.tarinfo: TarInfo = tarinfo
        super().__init__(f"member {tarinfo.name!r} has an absolute path")


class OutsideDestinationError(FilterError):
    def __init__(self, tarinfo: TarInfo, path: str) -> None:
        self.tarinfo: TarInfo = tarinfo
        super().__init__(f"{tarinfo.name!r} would be extracted to {path!r}, which is outside the destination")


class SpecialFileError(FilterError):
    def __init__(self, tarinfo: TarInfo) -> None:
        self.tarinfo: TarInfo = tarinfo
        super().__init__(f"{tarinfo.name!r} is a special file")


class AbsoluteLinkError(FilterError):
    def __init__(self, tarinfo: TarInfo) -> None:
        self.tarinfo: TarInfo = tarinfo
        super().__init__(f"{tarinfo.name!r} is a link to an absolute path")


class LinkOutsideDestinationError(FilterError):
    def __init__(self, tarinfo: TarInfo, path: str) -> None:
        self.tarinfo: TarInfo = tarinfo
        super().__init__(f"{tarinfo.name!r} would link to {path!r}, which is outside the destination")


class LinkFallbackError(FilterError):
    def __init__(self, tarinfo: TarInfo, path: str) -> None:
        self.tarinfo: TarInfo = tarinfo
        super().__init__(f"link {tarinfo.name!r} would be extracted as a copy of {path!r}, which was rejected")


def rounded(size: int) -> int:
    if size < 0:
        raise InvalidHeaderError("invalid offset")
    return (size + BLOCKSIZE - 1) // BLOCKSIZE * BLOCKSIZE


def filled(data: bytes) -> bytes:
    return data + b"\0" * (rounded(len(data)) - len(data))


def text_in(field: bytes, encoding: str, errors: str) -> str:
    return field.partition(b"\0")[0].decode(encoding, errors)


def number_in(field: bytes) -> int:
    if field[0] in (128, 255):
        is_below = field[0] == 255
        low = int.from_bytes(field[-7:], "big")
        if len(field[1:-7].strip(b"\xff" if is_below else b"\0")) > 0:
            raise InvalidHeaderError("invalid header")
        return low - (1 << 56) if is_below else low
    try:
        text = field.partition(b"\0")[0].decode("ascii").strip()
        return 0 if text == "" else int(text, 8)
    except ValueError:
        raise InvalidHeaderError("invalid header") from None


def sums_of(block: bytes) -> tuple[int, int]:
    total = 256
    high = 0
    for at in range(BLOCKSIZE):
        if at < 148 or at >= 156:
            byte = block[at]
            total += byte
            high += byte >> 7
    return total, total - 256 * high


def text_field(text: str, length: int, encoding: str, errors: str) -> bytes:
    raw = text.encode(encoding, errors)[:length]
    return raw + b"\0" * (length - len(raw))


def number_field(value: int, digits: int, layout: int) -> bytes:
    if 0 <= value < 1 << 3 * (digits - 1):
        return f"{value:o}".rjust(digits - 1, "0").encode("ascii") + b"\0"
    if layout != GNU_FORMAT or digits == 8 and not -(1 << 56) <= value < 1 << 56:
        raise ValueError("overflow in number field")
    if value >= 0:
        return b"\x80" + value.to_bytes(digits - 1, "big")
    return b"\xff" + value.to_bytes(digits - 1, "big", signed=True)


def block_of(entry: Entry, layout: int, magic: bytes, encoding: str, errors: str, prefix: str = "") -> bytes:
    is_device = entry.type in (CHRTYPE, BLKTYPE)
    mtime = entry.mtime
    parts = [
        text_field(entry.name, 100, encoding, errors),
        number_field(entry.mode & 0o7777, 8, layout),
        number_field(entry.uid, 8, layout),
        number_field(entry.gid, 8, layout),
        number_field(entry.size, 12, layout),
        number_field(int(mtime), 12, layout),
        b"        ",
        entry.type,
        text_field(entry.linkname, 100, encoding, errors),
        magic,
        text_field(entry.uname, 32, encoding, errors),
        text_field(entry.gname, 32, encoding, errors),
        number_field(entry.devmajor, 8, layout) if is_device else b"\0" * 8,
        number_field(entry.devminor, 8, layout) if is_device else b"\0" * 8,
        text_field(prefix, 155, encoding, errors),
        b"\0" * 12,
    ]
    block = b"".join(parts)
    return block[:148] + f"{sums_of(block)[0]:06o}\0".encode("ascii") + block[155:]


def long_header(text: str, kind: bytes, encoding: str, errors: str) -> bytes:
    data = text.encode(encoding, errors) + b"\0"
    return extra_block("././@LongLink", kind, len(data), GNU_MAGIC) + filled(data)


def extra_block(name: str, kind: bytes, size: int, magic: bytes) -> bytes:
    entry = Entry(name)
    entry.mode = 0
    entry.type = kind
    entry.size = size
    return block_of(entry, USTAR_FORMAT, magic, "ascii", "replace")


def record_of(key: str, value: str) -> bytes:
    body = f" {key}={value}\n".encode()
    size = 0
    grown = len(body) + 1
    while grown != size:
        size = grown
        grown = len(body) + len(str(size))
    return f"{size}".encode() + body


def records_of(held: dict[str, str], kind: bytes) -> bytes:
    records = b"".join([record_of(key, value) for key, value in held.items()])
    return extra_block("././@PaxHeader", kind, len(records), POSIX_MAGIC) + filled(records)


def split_name(name: str, encoding: str, errors: str) -> tuple[str, str]:
    at = name.find("/")
    while at >= 0:
        if len(name[:at].encode(encoding, errors)) <= 155 and len(name[at + 1 :].encode(encoding, errors)) <= 100:
            return name[:at], name[at + 1 :]
        at = name.find("/", at + 1)
    raise ValueError("name is too long")


def header_of(given: Entry, layout: int, encoding: str, errors: str) -> bytes:
    entry = given.copy()
    if entry.type == DIRTYPE and not entry.name.endswith("/"):
        entry.name += "/"
    if layout == PAX_FORMAT:
        return pax_header(entry)
    if layout not in (USTAR_FORMAT, GNU_FORMAT):
        raise ValueError("invalid format")
    is_long_link = len(entry.linkname.encode(encoding, errors)) > 100
    is_long_name = len(entry.name.encode(encoding, errors)) > 100
    if layout == USTAR_FORMAT:
        if is_long_link:
            raise ValueError("linkname is too long")
        prefix = ""
        if is_long_name:
            prefix, entry.name = split_name(entry.name, encoding, errors)
        return block_of(entry, layout, POSIX_MAGIC, encoding, errors, prefix)
    before = long_header(entry.linkname, GNUTYPE_LONGLINK, encoding, errors) if is_long_link else b""
    if is_long_name:
        before += long_header(entry.name, GNUTYPE_LONGNAME, encoding, errors)
    return before + block_of(entry, layout, GNU_MAGIC, encoding, errors)


def pax_header(entry: inout[Entry]) -> bytes:
    held = entry.pax_headers.copy()
    texts = [("path", entry.name, 100), ("linkpath", entry.linkname, 100), ("uname", entry.uname, 32), ("gname", entry.gname, 32)]
    for key, text, length in texts:
        if key not in held and (not text.isascii() or len(text) > length):
            held[key] = text
    entry.uid = fitting(held, "uid", entry.uid, 8)
    entry.gid = fitting(held, "gid", entry.gid, 8)
    entry.size = fitting(held, "size", entry.size, 12)
    mtime = entry.mtime
    if isinstance(mtime, float):
        whole = round(mtime)
        if "mtime" not in held:
            held["mtime"] = str(mtime)
        entry.mtime = whole if 0 <= whole < 1 << 33 else 0
    else:
        entry.mtime = fitting(held, "mtime", mtime, 12)
    before = records_of(held, XHDTYPE) if len(held) > 0 else b""
    return before + block_of(entry, USTAR_FORMAT, POSIX_MAGIC, "ascii", "replace")


def fitting(held: inout[dict[str, str]], key: str, value: int, digits: int) -> int:
    if 0 <= value < 1 << 3 * (digits - 1):
        return value
    if key not in held:
        held[key] = str(value)
    return 0


def pairs_in(block: bytes, at: int, count: int, skips: bool) -> list[tuple[int, int]]:
    made: list[tuple[int, int]] = []
    for place in range(at, at + 24 * count, 24):
        try:
            offset = number_in(block[place : place + 12])
            size = number_in(block[place + 12 : place + 24])
        except InvalidHeaderError:
            break
        if not skips or offset != 0 and size != 0:
            made.append((offset, size))
    return made


def whole_or_zero(value: str) -> int:
    try:
        return int(value)
    except ValueError:
        return 0


def float_or_zero(value: str) -> int | float:
    try:
        return float(value)
    except ValueError:
        return 0


def apply_pax(entry: inout[Entry], held: dict[str, str]) -> None:
    for key, value in held.items():
        if key == "path":
            entry.name = value.rstrip("/")
        elif key == "GNU.sparse.name":
            entry.name = value
        elif key == "linkpath":
            entry.linkname = value
        elif key == "uname":
            entry.uname = value
        elif key == "gname":
            entry.gname = value
        elif key == "mtime":
            entry.mtime = float_or_zero(value)
        elif key == "uid":
            entry.uid = whole_or_zero(value)
        elif key == "gid":
            entry.gid = whole_or_zero(value)
        elif key == "size":
            entry.size = whole_or_zero(value)
        elif key in ("GNU.sparse.size", "GNU.sparse.realsize"):
            entry.size = int(value)
    entry.pax_headers = held.copy()


def whole_in(digits: bytes) -> int:
    try:
        return int(digits.decode("ascii"))
    except ValueError:
        raise InvalidHeaderError("invalid header") from None


def records_in(block: bytes, encoding: str, errors: str) -> list[tuple[str, str]]:
    raw: list[tuple[bytes, bytes]] = []
    at = 0
    charset = ""
    while at < len(block) and block[at] != 0:
        space = block.find(b" ", at, at + 21)
        if space <= at or not block[at:space].isdigit():
            raise InvalidHeaderError("invalid header")
        end = at + whole_in(block[at:space])
        if end - at < 5 or end > len(block) or block[end - 1] != 10:
            raise InvalidHeaderError("invalid header")
        key, equals, value = block[space + 1 : end - 1].partition(b"=")
        if len(key) == 0 or len(equals) == 0:
            raise InvalidHeaderError("invalid header")
        if key == b"hdrcharset" and charset == "":
            charset = encoding if value == b"BINARY" else "utf-8"
        raw.append((key, value))
        at = end
    made: list[tuple[str, str]] = []
    for key, value in raw:
        name = pax_text(key, "utf-8", "utf-8", errors)
        is_name = name in ("path", "linkpath", "uname", "gname") and charset != ""
        made.append((name, pax_text(value, charset if is_name else "utf-8", encoding if is_name else "utf-8", errors)))
    return made


def pax_text(raw: bytes, encoding: str, other: str, errors: str) -> str:
    try:
        return raw.decode(encoding)
    except UnicodeDecodeError:
        return raw.decode(other, errors)


class Forward(OpenFile):
    def __init__(self, source: Cell[OpenFile]) -> None:
        super().__init__(None, "r", -1, False)
        self.is_closed = False
        self.source: Cell[OpenFile] = source
        self.passed: int = 0
        self.called(source.at().name, False, True)

    def pull(self: inout[Self], into: str, at: int, room: int) -> int:
        part = self.source.at().chunk(room)
        raw_text_fill(into, at, part.held, 0, len(part))
        self.passed += len(part)
        return len(part)

    def move(self: inout[Self], by: int, whence: int) -> int:
        wanted = by + (self.passed if whence == 1 else 0)
        if wanted < self.passed:
            raise StreamError("seeking backwards is not allowed")
        while self.passed < wanted:
            part = self.source.at().chunk(min(wanted - self.passed, BLOCK))
            if len(part) == 0:
                break
            self.passed += len(part)
        return self.passed


class Piece(OpenFile):
    def __init__(self, source: Cell[OpenFile], entry: Entry) -> None:
        super().__init__(None, "r", -1, False)
        self.is_closed = False
        self.source: Cell[OpenFile] = source
        self.size: int = entry.size
        self.passed: int = 0
        self.spans: list[tuple[int, int, int]] = []
        self.called(entry.name, False, True)
        last = 0
        place = entry.offset_data
        for offset, size in entry.spans if entry.is_sparse else [(0, entry.size)]:
            if offset > last:
                self.spans.append((last, offset, -1))
            self.spans.append((offset, offset + size, place))
            place += size
            last = offset + size
        if last < self.size:
            self.spans.append((last, self.size, -1))

    def pull(self: inout[Self], into: str, at: int, room: int) -> int:
        count = min(room, self.size - self.passed)
        if count <= 0:
            return 0
        part = b""
        for start, stop, place in self.spans:
            if start <= self.passed < stop:
                count = min(count, stop - self.passed)
                if place < 0:
                    part = b"\0" * count
                else:
                    self.source.at().seek(place + self.passed - start, 0)
                    part = self.source.at().read(count)
                break
        if len(part) != count:
            raise ReadError("unexpected end of data")
        raw_text_fill(into, at, part.held, 0, count)
        self.passed += count
        return count

    def rest(self: inout[Self]) -> int:
        return min(self.size - self.passed, BLOCK)

    def move(self: inout[Self], by: int, whence: int) -> int:
        wanted = by + (self.passed if whence == 1 else self.size if whence == 2 else 0)
        self.passed = max(min(wanted, self.size), 0)
        return self.passed


class Reel:
    def __init__(self, raw: Cell[OpenFile], mode: str, is_given: bool) -> None:
        self.raw: Cell[OpenFile] = raw
        self.mode: str = mode
        self.is_given: bool = is_given
        self.layout: int = DEFAULT_FORMAT
        self.encoding: str = ENCODING
        self.errors: str = "strict"
        self.skips_zeros: bool = False
        self.pax_headers: dict[str, str] = {}
        self.members: list[TarInfo] = []
        self.is_loaded: bool = False
        self.is_closed: bool = False
        self.offset: int = 0
        self.has_first: bool = False

    def must_be_open(self, modes: str) -> None:
        if self.is_closed:
            raise OSError("TarFile is closed")
        if self.mode not in modes:
            raise OSError(f"bad operation for mode {self.mode!r}")

    def begin(self: inout[Self], held: dict[str, str] | None) -> None:
        if held is not None and self.layout == PAX_FORMAT:
            self.pax_headers = held.copy()
        if self.mode == "r":
            self.offset = self.raw.at().tell()
            self.read_next()
            self.has_first = len(self.members) > 0
            return
        if self.mode == "a":
            self.find_end()
        self.is_loaded = True
        if len(self.pax_headers) > 0:
            self.put(records_of(self.pax_headers, XGLTYPE))

    def find_end(self: inout[Self]) -> None:
        while True:
            self.raw.at().seek(self.offset, 0)
            try:
                self.members.append(self.member(True, 0))
            except EOFHeaderError:
                self.raw.at().seek(self.offset, 0)
                return
            except HeaderError as wrong:
                raise ReadError(str(wrong)) from None

    def put(self: inout[Self], data: bytes) -> None:
        self.raw.at().write(data)
        self.offset += len(data)

    def next_member(self: inout[Self]) -> TarInfo | None:
        if self.has_first:
            self.has_first = False
            return self.members[0]
        return self.read_next()

    def read_next(self: inout[Self]) -> TarInfo | None:
        raw = self.raw.at()
        if self.offset != raw.tell():
            if self.offset == 0:
                return None
            raw.seek(self.offset - 1, 0)
            if len(raw.read(1)) == 0:
                raise ReadError("unexpected end of data")
        while True:
            made = self.tried()
            if made is not None:
                self.members.append(made)
                return made
            if not self.skips_zeros or self.is_loaded:
                self.is_loaded = True
                return None

    def tried(self: inout[Self]) -> TarInfo | None:
        is_first = self.offset == 0
        try:
            return self.member(True, 0)
        except (EOFHeaderError, InvalidHeaderError) as wrong:
            if self.skips_zeros:
                self.offset += BLOCKSIZE
            elif is_first and isinstance(wrong, InvalidHeaderError):
                raise ReadError(str(wrong)) from None
        except EmptyHeaderError:
            if is_first:
                raise ReadError("empty file") from None
            self.is_loaded = True
        except TruncatedHeaderError as wrong:
            if is_first:
                raise ReadError(str(wrong)) from None
            self.is_loaded = True
        except SubsequentHeaderError as wrong:
            raise ReadError(str(wrong)) from None
        except zlib_error as wrong:
            raise ReadError(f"zlib error: {wrong}") from None
        return None

    def member(self: inout[Self], checks_folder: bool, depth: int) -> TarInfo:
        if depth > DEEPEST:
            raise RecursionError("maximum recursion depth exceeded")
        block = self.raw.at().read(BLOCKSIZE)
        info = TarInfo()
        entry = info.about()
        self.read_block(entry, block, checks_folder)
        entry.offset = self.raw.at().tell() - BLOCKSIZE
        if entry.type in (GNUTYPE_LONGNAME, GNUTYPE_LONGLINK):
            return self.after_long(entry, depth)
        if entry.type == GNUTYPE_SPARSE:
            self.read_sparse(entry, block)
            return info
        if entry.type in (XHDTYPE, XGLTYPE, SOLARIS_XHDTYPE):
            return self.after_pax(entry, depth)
        entry.offset_data = self.raw.at().tell()
        self.offset = entry.offset_data + (rounded(entry.size) if entry.has_data() else 0)
        apply_pax(entry, self.pax_headers)
        if entry.type == DIRTYPE:
            entry.name = entry.name.rstrip("/")
        return info

    def read_block(self, entry: inout[Entry], block: bytes, checks_folder: bool) -> None:
        if len(block) == 0:
            raise EmptyHeaderError("empty header")
        if len(block) != BLOCKSIZE:
            raise TruncatedHeaderError("truncated header")
        if len(block.strip(b"\0")) == 0:
            raise EOFHeaderError("end of file header")
        entry.chksum = number_in(block[148:156])
        if entry.chksum not in sums_of(block):
            raise InvalidHeaderError("bad checksum")
        entry.name = text_in(block[:100], self.encoding, self.errors)
        entry.mode = number_in(block[100:108])
        entry.uid = number_in(block[108:116])
        entry.gid = number_in(block[116:124])
        entry.size = number_in(block[124:136])
        entry.mtime = number_in(block[136:148])
        entry.type = block[156:157]
        entry.linkname = text_in(block[157:257], self.encoding, self.errors)
        entry.uname = text_in(block[265:297], self.encoding, self.errors)
        entry.gname = text_in(block[297:329], self.encoding, self.errors)
        entry.devmajor = number_in(block[329:337])
        entry.devminor = number_in(block[337:345])
        if checks_folder and entry.type == AREGTYPE and entry.name.endswith("/"):
            entry.type = DIRTYPE
        if entry.type == DIRTYPE:
            entry.name = entry.name.rstrip("/")
        prefix = text_in(block[345:500], self.encoding, self.errors)
        if prefix != "" and entry.type not in (GNUTYPE_LONGNAME, GNUTYPE_LONGLINK, GNUTYPE_SPARSE):
            entry.name = f"{prefix}/{entry.name}"

    def following(self: inout[Self], depth: int) -> TarInfo:
        try:
            return self.member(False, depth + 1)
        except HeaderError as wrong:
            raise SubsequentHeaderError(str(wrong)) from None

    def after_long(self: inout[Self], given: Entry, depth: int) -> TarInfo:
        raw = self.read_all(given.size)
        info = self.following(depth)
        entry = info.about()
        text = text_in(raw, self.encoding, self.errors)
        entry.offset = given.offset
        if given.type == GNUTYPE_LONGNAME:
            entry.name = text
        else:
            entry.linkname = text
        if entry.type == DIRTYPE:
            entry.name = entry.name.removesuffix("/")
        return info

    def read_all(self: inout[Self], size: int) -> bytes:
        return self.raw.at().read(rounded(size))

    def read_sparse(self: inout[Self], entry: inout[Entry], block: bytes) -> None:
        entry.spans = pairs_in(block, 386, 4, False)
        size = number_in(block[483:495])
        goes_on = block[482] != 0
        while goes_on:
            more = self.raw.at().read(BLOCKSIZE)
            if len(more) != BLOCKSIZE:
                raise ReadError("unexpected end of data")
            entry.spans += pairs_in(more, 0, 21, True)
            goes_on = more[504] != 0
        entry.is_sparse = True
        entry.offset_data = self.raw.at().tell()
        self.offset = entry.offset_data + rounded(entry.size)
        entry.size = size

    def after_pax(self: inout[Self], given: Entry, depth: int) -> TarInfo:
        records = records_in(self.read_all(given.size), self.encoding, self.errors)
        held = self.pax_headers.copy()
        for key, value in records:
            held[key] = value
        if given.type == XGLTYPE:
            self.pax_headers = held.copy()
        info = self.following(depth)
        entry = info.about()
        self.read_pax_spans(entry, held, records)
        if given.type == XGLTYPE:
            return info
        apply_pax(entry, held)
        if "size" in held:
            self.offset = entry.offset + BLOCKSIZE
            if entry.has_data():
                self.offset += rounded(whole_or_zero(held["size"]))
        entry.offset = given.offset
        return info

    def read_pax_spans(
        self: inout[Self], entry: inout[Entry], held: dict[str, str], records: list[tuple[str, str]]
    ) -> None:
        numbers: list[int] = []
        if "GNU.sparse.map" in held:
            numbers = [int(part) for part in held["GNU.sparse.map"].split(",")]
        elif "GNU.sparse.size" in held:
            try:
                numbers = [int(value) for key, value in records if key in ("GNU.sparse.offset", "GNU.sparse.numbytes")]
            except ValueError:
                raise InvalidHeaderError("invalid header") from None
        elif held.get("GNU.sparse.major") == "1" and held.get("GNU.sparse.minor") == "0":
            numbers = self.read_map()
            entry.offset_data = self.raw.at().tell()
        else:
            return
        entry.is_sparse = True
        entry.spans = [(numbers[at], numbers[at + 1]) for at in range(0, len(numbers) - 1, 2)]

    def read_map(self: inout[Self]) -> list[int]:
        made: list[int] = []
        data = b""
        count = -1
        while count < 0 or len(made) < count:
            line, end, rest = data.partition(b"\n")
            if len(end) == 0:
                more = self.raw.at().read(BLOCKSIZE)
                if len(more) == 0:
                    raise ReadError("unexpected end of data")
                data += more
                continue
            data = rest
            if count < 0:
                count = 2 * whole_in(line)
            else:
                made.append(whole_in(line))
        return made

    def load(self: inout[Self]) -> None:
        self.has_first = self.has_first and self.is_loaded
        while not self.is_loaded:
            self.read_next()

    def finish(self: inout[Self], is_ended: bool) -> None:
        if self.is_closed:
            return
        self.is_closed = True
        try:
            if is_ended and self.mode != "r":
                self.put(b"\0" * (2 * BLOCKSIZE))
                rest = self.offset % RECORDSIZE
                if rest > 0:
                    self.raw.at().write(b"\0" * (RECORDSIZE - rest))
        finally:
            if not self.is_given:
                self.raw.at().close()


def is_inside(place: str, folder: str) -> bool:
    return place == folder or place.startswith(folder if folder.endswith("/") else f"{folder}/")


def narrowed(member: TarInfo, dest_path: str, for_data: bool) -> TarInfo:
    made = member.twin()
    entry = made.about()
    folder = real_path(dest_path, True, True)
    entry.name = member.name.lstrip("/")
    if ".." in entry.name.split("/"):
        entry.name = path.normpath(entry.name)
    target = real_path(path.join(folder, entry.name), True, True)
    if not is_inside(target, folder):
        raise OutsideDestinationError(member, target)
    entry.mode &= 0o755
    if not for_data:
        return made
    if member.isreg() or member.islnk():
        if entry.mode & 0o100 == 0:
            entry.mode &= ~0o111
        entry.mode |= 0o600
    elif member.isdir() or member.issym():
        entry.has_mode = False
    else:
        raise SpecialFileError(member)
    entry.has_owner = False
    if member.islnk() or member.issym():
        if member.linkname.startswith("/"):
            raise AbsoluteLinkError(member)
        if target == folder:
            raise OutsideDestinationError(member, target)
        entry.linkname = path.normpath(member.linkname)
        above = path.dirname(entry.name.rstrip("/")) if member.issym() else ""
        reached = real_path(path.join(folder, above, entry.linkname), True, True)
        if not is_inside(reached, folder):
            raise LinkOutsideDestinationError(member, reached)
    return made


def fully_trusted_filter(member: TarInfo, dest_path: str) -> TarInfo | None:
    return member


def tar_filter(member: TarInfo, dest_path: str) -> TarInfo | None:
    return narrowed(member, dest_path, False)


def data_filter(member: TarInfo, dest_path: str) -> TarInfo | None:
    return narrowed(member, dest_path, True)


def named_filter(name: str) -> Callable[[TarInfo, str], TarInfo | None]:
    if name == "data":
        return data_filter
    if name == "tar":
        return tar_filter
    if name == "fully_trusted":
        return fully_trusted_filter
    raise ValueError(f"filter {name!r} not found")


def kind_of(mode: int) -> bytes:
    kinds = {8: REGTYPE, 10: SYMTYPE, 1: FIFOTYPE, 2: CHRTYPE, 4: DIRTYPE, 6: BLKTYPE}
    return kinds.get(mode >> 12 & 15, b"")


def known_owner(name: str, number: int, is_group: bool) -> int:
    found = -1 if name == "" else owner_number(name, is_group)
    return number if found < 0 else found


def set_owner(entry: Entry, target: str, numeric_owner: bool) -> None:
    if geteuid() != 0 or not entry.has_owner or entry.type == SYMTYPE:
        return
    try:
        uid = entry.uid if numeric_owner else known_owner(entry.uname, entry.uid, False)
        gid = entry.gid if numeric_owner else known_owner(entry.gname, entry.gid, True)
        chown(target, uid, gid)
    except (OSError, OverflowError) as wrong:
        raise ExtractError("could not change owner") from wrong


def set_mode(entry: Entry, target: str) -> None:
    if entry.has_mode:
        try:
            chmod(target, entry.mode)
        except OSError as wrong:
            raise ExtractError("could not change mode") from wrong


def set_time(entry: Entry, target: str) -> None:
    try:
        stamp = float(entry.mtime)
        utime(target, (stamp, stamp))
    except OSError as wrong:
        raise ExtractError("could not change modification time") from wrong


def copy_to(source: inout[OpenFile], target: inout[OpenFile], size: int, lack: str) -> None:
    left = size
    while left > 0:
        part = source.read(min(left, BLOCK))
        if len(part) == 0:
            if lack == "":
                raise OSError("unexpected end of data")
            raise ReadError(lack)
        target.write(part)
        left -= len(part)


def listed(info: TarInfo, verbose: bool) -> str:
    name = f"{info.name}/" if info.isdir() else info.name
    if not verbose:
        return f"{name} "
    kinds = {REGTYPE: 8, SYMTYPE: 10, FIFOTYPE: 1, CHRTYPE: 2, DIRTYPE: 4, BLKTYPE: 6}
    owner = info.uname if info.uname != "" else str(info.uid)
    group = info.gname if info.gname != "" else str(info.gid)
    size = f"{info.devmajor},{info.devminor}" if info.ischr() or info.isblk() else str(info.size)
    when = localtime(info.mtime)
    date = f"{when.tm_year}-{when.tm_mon:02}-{when.tm_mday:02} {when.tm_hour:02}:{when.tm_min:02}:{when.tm_sec:02}"
    made = f"{filemode(kinds.get(info.type, 0) << 12 | info.mode)} {owner}/{group} {size:>10} {date} {name} "
    if info.issym():
        made += f"-> {info.linkname} "
    if info.islnk():
        made += f"link to {info.linkname} "
    return made


class TarFile:
    name: str | None
    mode: str
    format: int
    errorlevel: int
    dereference: bool

    def __init__(
        self,
        name: AnyPath | None = None,
        mode: str = "r",
        fileobj: BinaryIO | None = None,
        format: int | None = None,
        *,
        dereference: bool = False,
        ignore_zeros: bool = False,
        encoding: str | None = None,
        errors: str = "surrogateescape",
        pax_headers: dict[str, str] | None = None,
        errorlevel: int = 1,
    ) -> None:
        if mode not in ("r", "a", "w", "x"):
            raise ValueError("mode must be 'r', 'a', 'w' or 'x'")
        how = mode
        if fileobj is not None:
            raw = fileobj.stream()
            label = raw.at().name if name is None else fspath(name)
        elif name is None:
            raise TypeError("expected str, bytes or os.PathLike object, not NoneType")
        else:
            label = fspath(name)
            how = "w" if mode == "a" and not path.exists(label) else mode
            raw = cell(OpenFile(label, {"r": "rb", "a": "r+b", "w": "wb"}.get(how, "xb"), -1, True))
        reel = Reel(raw, how, fileobj is not None)
        reel.layout = DEFAULT_FORMAT if format is None else format
        reel.encoding = ENCODING if encoding is None else encoding
        reel.errors = "strict" if errors == "surrogateescape" else errors
        reel.skips_zeros = ignore_zeros
        if mode != "r" and fileobj is not None and raw.at().can_move():
            reel.offset = raw.at().tell()
        reel.begin(pax_headers)
        self.__held: Cell[Reel] = cell(reel)
        self.name = None if label == "" else path.abspath(label)
        self.mode = how
        self.format = DEFAULT_FORMAT if format is None else format
        self.errorlevel = errorlevel
        self.dereference = dereference
        self.__inodes: dict[tuple[int, int], str] = {}
        self.__owners: dict[int, str] = {}
        self.__groups: dict[int, str] = {}

    @staticmethod
    def open(
        name: AnyPath | None = None,
        mode: str = "r",
        fileobj: BinaryIO | None = None,
        bufsize: int = RECORDSIZE,
        *,
        format: int | None = None,
        dereference: bool = False,
        ignore_zeros: bool = False,
        encoding: str | None = None,
        errors: str = "surrogateescape",
        pax_headers: dict[str, str] | None = None,
        errorlevel: int = 1,
        compresslevel: int = 9,
    ) -> "TarFile":
        return open(
            name,
            mode,
            fileobj,
            bufsize,
            format=format,
            dereference=dereference,
            ignore_zeros=ignore_zeros,
            encoding=encoding,
            errors=errors,
            pax_headers=pax_headers,
            errorlevel=errorlevel,
            compresslevel=compresslevel,
        )

    @inner
    def owns(self) -> None:
        self.__held.at().is_given = False

    @property
    def closed(self) -> bool:
        return self.__held.at().is_closed

    @property
    def offset(self) -> int:
        return self.__held.at().offset

    @property
    def pax_headers(self) -> dict[str, str]:
        return self.__held.at().pax_headers.copy()

    def __enter__(self) -> Self:
        self.__held.at().must_be_open("raxw")
        return self

    def __exit__(self: inout[Self], kind: type[BaseException] | None, error: BaseException | None, trace: object) -> None:
        self.__held.at().finish(error is None)

    @inner
    def __at(self, at: int) -> TarInfo | None:
        reel = self.__held.at()
        reel.has_first = False
        if at >= len(reel.members) and not reel.is_loaded:
            reel.read_next()
        return reel.members[at] if at < len(reel.members) else None

    def __iter__(self) -> Iterator[TarInfo]:
        at = 0
        while True:
            info = self.__at(at)
            if info is None:
                return
            at += 1
            yield info

    def close(self: inout[Self]) -> None:
        self.__held.at().finish(True)

    def next(self) -> TarInfo | None:
        self.__held.at().must_be_open("ra")
        return self.__held.at().next_member()

    @property
    def members(self) -> list[TarInfo]:
        return self.__held.at().members.copy()

    def getmembers(self) -> list[TarInfo]:
        self.__held.at().must_be_open("raxw")
        self.__held.at().load()
        return self.__held.at().members.copy()

    def getnames(self) -> list[str]:
        return [info.name for info in self.getmembers()]

    def getmember(self, name: str) -> TarInfo:
        wanted = name.rstrip("/")
        for info in reversed(self.getmembers()):
            if info.name == wanted:
                return info
        raise KeyError(f"filename {name!r} not found")

    def gettarinfo(
        self: inout[Self],
        name: AnyPath | None = None,
        arcname: AnyPath | None = None,
        fileobj: BinaryIO | None = None,
    ) -> TarInfo:
        given = "" if name is None else fspath(name)
        if fileobj is not None:
            given = fileobj.name
        made = self.__described(given, given if arcname is None else fspath(arcname))
        if made is None:
            raise ValueError(f"{given!r} is a socket, which an archive does not hold")
        return made

    @inner
    def __described(self: inout[Self], name: str, arcname: str) -> TarInfo | None:
        self.__held.at().must_be_open("awx")
        found = stat(name) if self.dereference else lstat(name)
        kind = kind_of(found.st_mode)
        if kind == b"":
            return None
        info = TarInfo(arcname.lstrip("/"))
        entry = info.about()
        entry.type = kind
        if kind == REGTYPE:
            inode = (found.st_ino, found.st_dev)
            first = self.__inodes.get(inode, entry.name)
            if not self.dereference and found.st_nlink > 1 and first != entry.name:
                entry.type = LNKTYPE
                entry.linkname = first
            else:
                entry.size = found.st_size
                self.__inodes[inode] = entry.name
        elif kind == SYMTYPE:
            entry.linkname = readlink(name)
        elif kind in (CHRTYPE, BLKTYPE):
            entry.devmajor = major(found.st_rdev)
            entry.devminor = minor(found.st_rdev)
        entry.mode = found.st_mode
        entry.uid = found.st_uid
        entry.gid = found.st_gid
        entry.mtime = found.st_mtime
        if entry.uid not in self.__owners:
            self.__owners[entry.uid] = owner_name(entry.uid, False)
        if entry.gid not in self.__groups:
            self.__groups[entry.gid] = owner_name(entry.gid, True)
        entry.uname = self.__owners[entry.uid]
        entry.gname = self.__groups[entry.gid]
        return info

    def add(
        self: inout[Self],
        name: AnyPath,
        arcname: AnyPath | None = None,
        recursive: bool = True,
        *,
        filter: Callable[[TarInfo], TarInfo | None] | None = None,
    ) -> None:
        given = fspath(name)
        shown = given if arcname is None else fspath(arcname)
        self.__held.at().must_be_open("awx")
        if self.name is not None and path.abspath(given) == self.name:
            return
        made = self.__described(given, shown)
        if made is None:
            return
        info = made if filter is None else filter(made)
        if info is None:
            return
        if info.isreg():
            self.__add_from(info, OpenFile(given, "rb", -1, True))
            return
        self.addfile(info)
        if info.isdir() and recursive:
            for part in sorted(listdir(given)):
                self.add(path.join(given, part), path.join(shown, part), recursive, filter=filter)

    def addfile(self: inout[Self], tarinfo: TarInfo, fileobj: BinaryIO | None = None) -> None:
        if fileobj is not None:
            self.__add_from(tarinfo, fileobj.stream().at())
            return
        self.__held.at().must_be_open("awx")
        if tarinfo.isreg() and tarinfo.size != 0:
            raise ValueError("fileobj not provided for non zero-size regular file")
        self.__put_header(tarinfo)

    @inner
    def __put_header(self, info: TarInfo) -> None:
        reel = self.__held.at()
        reel.must_be_open("awx")
        kept = info.twin()
        reel.put(header_of(kept.about(), reel.layout, reel.encoding, reel.errors))
        reel.members.append(kept)

    @inner
    def __add_from(self, info: TarInfo, source: inout[OpenFile]) -> None:
        self.__put_header(info)
        reel = self.__held.at()
        size = info.size
        copy_to(source, reel.raw.at(), size, "")
        reel.raw.at().write(b"\0" * (rounded(size) - size))
        reel.offset += rounded(size)

    @inner
    def __find(self, name: str, before: TarInfo | None) -> TarInfo:
        wanted = path.normpath(name)
        passes = before is None
        for info in reversed(self.getmembers()):
            if passes and path.normpath(info.name) == wanted:
                return info
            if before is not None and info.offset == before.offset:
                passes = True
        raise KeyError(f"linkname {name!r} not found")

    @inner
    def __link_of(self, info: TarInfo) -> TarInfo:
        if info.islnk():
            return self.__find(info.linkname, info)
        above = path.dirname(info.name)
        return self.__find("/".join([part for part in (above, info.linkname) if part != ""]), None)

    def extractfile(self, member: str | TarInfo) -> BinaryIO | None:
        self.__held.at().must_be_open("r")
        info = member if isinstance(member, TarInfo) else self.getmember(member)
        depth = 0
        while info.islnk() or info.issym():
            depth += 1
            if depth > DEEPEST:
                raise RecursionError("maximum recursion depth exceeded")
            if isinstance(self.__held.at().raw.at(), Forward):
                raise StreamError("cannot extract (sym)link as file object")
            info = self.__link_of(info)
        if not info.about().has_data():
            return None
        return BinaryIO(Piece(self.__held.at().raw, info.about()), "r")

    @inner
    def __filtered(
        self, info: TarInfo, chosen: Callable[[TarInfo, str], TarInfo | None], folder: str
    ) -> TarInfo | None:
        try:
            return chosen(info, folder)
        except (OSError, FilterError):
            if self.errorlevel > 0:
                raise
        except ExtractError:
            if self.errorlevel > 1:
                raise
        return None

    @inner
    def __extracted(
        self,
        info: TarInfo,
        folder: str,
        sets: bool,
        numeric_owner: bool,
        chosen: Callable[[TarInfo, str], TarInfo | None],
    ) -> None:
        self.__held.at().must_be_open("r")
        try:
            self.__place(info, path.join(folder, info.name), sets, numeric_owner, chosen, folder)
        except OSError:
            if self.errorlevel > 0:
                raise
        except ExtractError:
            if self.errorlevel > 1:
                raise

    @inner
    def __place(
        self,
        info: TarInfo,
        given: str,
        sets: bool,
        numeric_owner: bool,
        chosen: Callable[[TarInfo, str], TarInfo | None],
        folder: str,
    ) -> None:
        target = given.rstrip("/")
        above = path.dirname(target)
        if above != "" and not path.exists(above):
            makedirs(above, exist_ok=True)
        if info.isdir():
            try:
                mkdir(target, 0o700 if info.about().has_mode else 0o777)
            except FileExistsError:
                if not path.isdir(target):
                    raise
        elif info.isfifo():
            mkfifo(target)
        elif info.ischr() or info.isblk():
            entry = info.about()
            kind = 0o60000 if info.isblk() else 0o20000
            mknod(target, (entry.mode if entry.has_mode else 0o600) | kind, makedev(entry.devmajor, entry.devminor))
        elif info.islnk() or info.issym():
            self.__place_link(info, target, chosen, folder)
        else:
            out = OpenFile(target, "wb", -1, True)
            copy_to(Piece(self.__held.at().raw, info.about()), out, info.size, "unexpected end of data")
            out.close()
        if sets:
            set_owner(info.about(), target, numeric_owner)
            if not info.issym():
                set_mode(info.about(), target)
                set_time(info.about(), target)

    @inner
    def __place_link(
        self, info: TarInfo, target: str, chosen: Callable[[TarInfo, str], TarInfo | None], folder: str
    ) -> None:
        is_refused = False
        try:
            aim = path.join(folder, info.linkname)
            if info.issym() or path.exists(aim):
                if path.lexists(target):
                    unlink(target)
                if info.issym():
                    symlink(info.linkname, target)
                else:
                    link_to(path.realpath(aim), target)
                return
        except OSError:
            is_refused = True
        try:
            found = self.__link_of(info)
        except KeyError:
            if is_refused:
                raise ExtractError("unable to resolve link inside archive") from None
            raise
        try:
            chosen(found.replace(name=info.name), folder)
            made = chosen(found, folder)
        except (FilterError, OSError, ExtractError) as wrong:
            raise LinkFallbackError(info, found.name) from wrong
        if made is not None:
            self.__place(made, target, True, False, chosen, folder)

    def extract(
        self,
        member: str | TarInfo,
        path: AnyPath = "",
        set_attrs: bool = True,
        *,
        numeric_owner: bool = False,
        filter: str | Callable[[TarInfo, str], TarInfo | None] | None = None,
    ) -> None:
        folder = fspath(path)
        chosen = data_filter if filter is None else named_filter(filter) if isinstance(filter, str) else filter
        info = member if isinstance(member, TarInfo) else self.getmember(member)
        made = self.__filtered(info, chosen, folder)
        if made is not None:
            self.__extracted(made, folder, set_attrs, numeric_owner, chosen)

    def extractall(
        self,
        path: AnyPath = ".",
        members: list[TarInfo] | None = None,
        *,
        numeric_owner: bool = False,
        filter: str | Callable[[TarInfo, str], TarInfo | None] | None = None,
    ) -> None:
        folder = fspath(path)
        chosen = data_filter if filter is None else named_filter(filter) if isinstance(filter, str) else filter
        folders: list[tuple[str, int, TarInfo]] = []
        at = 0
        while True:
            info = self.__at(at) if members is None else members[at] if at < len(members) else None
            at += 1
            if info is None:
                break
            made = self.__filtered(info, chosen, folder)
            if made is None:
                continue
            if made.isdir():
                folders.append((info.name, -len(folders), info))
            self.__extracted(made, folder, not made.isdir(), numeric_owner, chosen)
        for _, _, info in sorted(folders, key=lambda row: (row[0], row[1]), reverse=True):
            self.__finish_folder(info, folder, numeric_owner, chosen)

    @inner
    def __finish_folder(
        self,
        info: TarInfo,
        folder: str,
        numeric_owner: bool,
        chosen: Callable[[TarInfo, str], TarInfo | None],
    ) -> None:
        try:
            made = chosen(info, folder)
            if made is None:
                return
            target = path.join(folder, made.name)
            if lstat(target).st_mode & 0o170000 != 0o040000:
                return
            set_owner(made.about(), target, numeric_owner)
            set_time(made.about(), target)
            set_mode(made.about(), target)
        except (FilterError, FileNotFoundError):
            return
        except ExtractError:
            if self.errorlevel > 1:
                raise

    def list(self, verbose: bool = True, *, members: list[TarInfo] | None = None) -> None:
        self.__held.at().must_be_open("raxw")
        for info in self.getmembers() if members is None else members:
            print(listed(info, verbose))


MARKS = [(b"\x1f\x8b", "gz"), (b"BZh", "bz2"), (b"\xfd7zXZ\0", "xz"), (b"\x28\xb5\x2f\xfd", "zst")]


def packing_of(raw: inout[OpenFile]) -> str:
    start = raw.read(6)
    if raw.at >= len(start):
        raw.at -= len(start)
    else:
        raw.seek(-len(start), 1)
    for mark, name in MARKS:
        if start.startswith(mark):
            must_be_known(name)
            return name
    return "tar"


def packing_at(name: AnyPath) -> str:
    raw = OpenFile(name, "rb", -1, True)
    found = packing_of(raw)
    raw.close()
    return found


def why_not_plain(name: str, fileobj: BinaryIO | None, place: int) -> str:
    if fileobj is not None:
        fileobj.stream().at().seek(place, 0)
    try:
        TarFile(None if name == "" else name, "r", fileobj)
    except ReadError as wrong:
        return str(wrong)
    return ""


def unread(first: str, last: str) -> str:
    lines = [
        "file could not be opened successfully:",
        f"- method gz: ReadError({first!r})",
        "- method bz2: ReadError('not a bzip2 file')",
        "- method xz: ReadError('not an lzma file')",
        "- method zst: ReadError('not a zstd file')",
        f"- method tar: ReadError({last!r})",
    ]
    return "\n".join(lines)


def must_be_known(packing: str) -> None:
    if packing in ("bz2", "xz", "zst"):
        raise NotImplementedError(f"typethon reads and writes plain and gzip archives, not {packing}")
    if packing not in ("tar", "gz"):
        raise CompressionError(f"unknown compression type {packing!r}")


def open(
    name: AnyPath | None = None,
    mode: str = "r",
    fileobj: BinaryIO | None = None,
    bufsize: int = RECORDSIZE,
    *,
    format: int | None = None,
    dereference: bool = False,
    ignore_zeros: bool = False,
    encoding: str | None = None,
    errors: str = "surrogateescape",
    pax_headers: dict[str, str] | None = None,
    errorlevel: int = 1,
    compresslevel: int = 9,
) -> TarFile:
    label = "" if name is None else fspath(name)
    if label == "" and fileobj is None:
        raise ValueError("nothing to open")
    is_stream = "|" in mode
    if not is_stream and ":" not in mode and mode not in ("r", "a", "w", "x"):
        raise ValueError("undiscernible mode")
    letter, _, kind = mode.partition("|" if is_stream else ":")
    how = "r" if letter == "" else letter
    if how not in ("r", "w") and (is_stream or how not in ("a", "x")):
        other = "'r', 'w' or 'x'" if kind == "gz" else "'r', 'a', 'w' or 'x'"
        raise ValueError("mode must be 'r' or 'w'" if is_stream else f"mode must be {other}")
    packing = "tar" if kind == "" else kind
    finds = kind == "*" or mode == "r"
    place = fileobj.stream().at().tell() if finds and not is_stream and fileobj is not None else 0
    if finds:
        packing = packing_at(label) if fileobj is None else packing_of(fileobj.stream().at())
    must_be_known(packing)
    if packing == "gz" and how == "a":
        raise ValueError("mode must be 'r', 'w' or 'x'")
    source = fileobj
    if packing == "gz":
        source = GzipFile(None if label == "" else label, f"{how}b", compresslevel, fileobj)
    elif is_stream and source is None:
        source = BinaryIO(OpenFile(label, f"{how}b", -1, True), how)
    if is_stream and how == "r" and source is not None:
        source = BinaryIO(Forward(source.stream()), how)
    try:
        made = TarFile(
            None if label == "" else label,
            how,
            source,
            format,
            dereference=dereference,
            ignore_zeros=ignore_zeros,
            encoding=encoding,
            errors=errors,
            pax_headers=pax_headers,
            errorlevel=errorlevel,
        )
    except OSError as wrong:
        if packing == "gz" and how == "r":
            raise ReadError("not a gzip file") from wrong
        raise
    except ReadError as wrong:
        if not finds or is_stream:
            raise
        first = str(wrong)
        last = first
        if packing == "gz":
            last = why_not_plain(label, fileobj, place)
        elif first != "empty file":
            first = "not a gzip file"
        raise ReadError(unread(first, last)) from None
    if packing == "gz" or is_stream:
        made.owns()
    return made


def is_tarfile[F: (AnyPath, BinaryIO)](name: F) -> bool:
    try:
        if isinstance(name, BinaryIO):
            raw = name.stream()
            place = raw.at().tell()
            open(None, "r", name)
            raw.at().seek(place, 0)
        else:
            open(name).close()
        return True
    except TarError:
        return False
