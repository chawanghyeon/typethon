from __future__ import annotations

import math
from typing import Final, Self

from typethon import inout
from typethon.libraries.zipfile.parts.definitions import PYTHON, local_time, normal, packed, permissions

BLOCKSIZE: Final = 512
DEEPEST: Final = 300
RECORDSIZE: Final = 10240
USTAR_FORMAT: Final = 0
GNU_FORMAT: Final = 1
PAX_FORMAT: Final = 2
DEFAULT_FORMAT: Final = 2
ENCODING: Final = "utf-8"
REGTYPE: Final = b"0"
AREGTYPE: Final = b"\x00"
LNKTYPE: Final = b"1"
SYMTYPE: Final = b"2"
CHRTYPE: Final = b"3"
BLKTYPE: Final = b"4"
DIRTYPE: Final = b"5"
FIFOTYPE: Final = b"6"
CONTTYPE: Final = b"7"
GNUTYPE_LONGNAME: Final = b"L"
GNUTYPE_LONGLINK: Final = b"K"
GNUTYPE_SPARSE: Final = b"S"
XHDTYPE: Final = b"x"
XGLTYPE: Final = b"g"
SOLARIS_XHDTYPE: Final = b"X"
MAGIC: Final = b"ustar\x0000"
GZIP_MARK: Final = b"\x1f\x8b"
SPARSE_KEY: Final = "GNU.sparse."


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


class FilterError(TarError):
    pass


class AbsolutePathError(FilterError):
    pass


class OutsideDestinationError(FilterError):
    pass


class SpecialFileError(FilterError):
    pass


class AbsoluteLinkError(FilterError):
    pass


class LinkOutsideDestinationError(FilterError):
    pass


class LinkFallbackError(FilterError):
    pass


class TarInfo:
    def __init__(self, name: str = "") -> None:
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
        self.ttw__after: int = 0
        self.pax_headers: dict[str, str] = {}

    @property
    def path(self) -> str:
        return self.name

    @path.setter
    def path(self: inout[Self], name: str) -> None:
        self.name = name

    @property
    def linkpath(self) -> str:
        return self.linkname

    @linkpath.setter
    def linkpath(self: inout[Self], linkname: str) -> None:
        self.linkname = linkname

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
        return False

    def isdev(self) -> bool:
        return self.type in (CHRTYPE, BLKTYPE, FIFOTYPE)

    def ttw__has_data(self) -> bool:
        without = (LNKTYPE, SYMTYPE, DIRTYPE, FIFOTYPE, CHRTYPE, BLKTYPE, GNUTYPE_LONGNAME, GNUTYPE_LONGLINK)
        return self.type not in without


def rounded(size: int) -> int:
    if size < 0:
        raise InvalidHeaderError("invalid offset")
    return (size + BLOCKSIZE - 1) // BLOCKSIZE * BLOCKSIZE


def filled(data: bytes) -> bytes:
    return data + b"\x00" * (rounded(len(data)) - len(data))


def field_text(field: bytes) -> str:
    return field.partition(b"\x00")[0].decode("utf-8")


def base_256(field: bytes) -> int:
    low = int.from_bytes(field[-7:], "big")
    lead = field[1:-7]
    below = field[:1] == b"\xff"
    if len(lead.strip(b"\xff" if below else b"\x00")) > 0:
        raise InvalidHeaderError("invalid header")
    return low - (1 << 56) if below else low


def field_number(field: bytes) -> int:
    if field[:1] in (b"\x80", b"\xff"):
        return base_256(field)
    try:
        text = field.partition(b"\x00")[0].decode("ascii").strip()
        return 0 if text == "" else int(text, 8)
    except ValueError:
        raise InvalidHeaderError("invalid header") from None


def checksums(block: bytes) -> tuple[int, int]:
    total = 256
    high = 0
    for byte in block[:148] + block[156:]:
        total += byte
        if byte > 127:
            high += 1
    return total, total - 256 * high


def read_header(data: bytes, at: int, dircheck: bool) -> TarInfo:
    block = data[at : at + BLOCKSIZE]
    if len(block) == 0:
        raise EmptyHeaderError("empty header")
    if len(block) != BLOCKSIZE:
        raise TruncatedHeaderError("truncated header")
    if len(block.strip(b"\x00")) == 0:
        raise EOFHeaderError("end of file header")
    info = TarInfo()
    info.chksum = field_number(block[148:156])
    total, signed = checksums(block)
    if info.chksum != total and info.chksum != signed:
        raise InvalidHeaderError("bad checksum")
    info.name = field_text(block[:100])
    info.mode = field_number(block[100:108])
    info.uid = field_number(block[108:116])
    info.gid = field_number(block[116:124])
    info.size = field_number(block[124:136])
    info.mtime = field_number(block[136:148])
    info.type = block[156:157]
    info.linkname = field_text(block[157:257])
    info.uname = field_text(block[265:297])
    info.gname = field_text(block[297:329])
    info.devmajor = field_number(block[329:337])
    info.devminor = field_number(block[337:345])
    info.offset = at
    if dircheck and info.type == AREGTYPE and info.name.endswith("/"):
        info.type = DIRTYPE
    if info.isdir():
        info.name = info.name.rstrip("/")
    prefix = field_text(block[345:500])
    if prefix != "" and info.type not in (GNUTYPE_LONGNAME, GNUTYPE_LONGLINK, GNUTYPE_SPARSE):
        info.name = f"{prefix}/{info.name}"
    return info


def pax_integer(value: str) -> int:
    try:
        return int(value)
    except ValueError:
        return 0


def pax_time(value: str) -> int | float:
    try:
        return float(value)
    except ValueError:
        return 0


def apply_pax(info: inout[TarInfo], held: dict[str, str]) -> None:
    for key, value in held.items():
        if key == "path":
            info.name = value.rstrip("/")
        elif key == "linkpath":
            info.linkname = value
        elif key == "uname":
            info.uname = value
        elif key == "gname":
            info.gname = value
        elif key == "mtime":
            info.mtime = pax_time(value)
        elif key == "uid":
            info.uid = pax_integer(value)
        elif key == "gid":
            info.gid = pax_integer(value)
        elif key == "size":
            info.size = pax_integer(value)
    info.pax_headers = held.copy()


def record_size(digits: bytes) -> int:
    if not digits.isdigit() or len(digits) > 18:
        return 0
    return int(digits.decode("ascii"))


def read_records(block: bytes, held: inout[dict[str, str]]) -> None:
    at = 0
    while at < len(block) and block[at] != 0:
        space = block.find(b" ", at, at + 21)
        size = record_size(block[at:space]) if space > at else 0
        end = at + size
        if size < 5 or end > len(block) or block[end - 1] != 10:
            raise InvalidHeaderError("invalid header")
        key, equals, value = block[space + 1 : end - 1].partition(b"=")
        if len(key) == 0 or len(equals) == 0:
            raise InvalidHeaderError("invalid header")
        held[key.decode("utf-8")] = value.decode("utf-8")
        at = end


def read_following(data: bytes, at: int, shared: inout[dict[str, str]], depth: int) -> TarInfo:
    if depth > DEEPEST:
        raise RecursionError("maximum recursion depth exceeded")
    try:
        return read_member(data, at, shared, depth + 1)
    except HeaderError as e:
        raise SubsequentHeaderError(str(e)) from None


def read_long(data: bytes, info: TarInfo, shared: inout[dict[str, str]], depth: int) -> TarInfo:
    start = info.offset + BLOCKSIZE
    end = start + rounded(info.size)
    found = read_following(data, end, shared, depth)
    text = field_text(data[start:end])
    found.offset = info.offset
    if info.type == GNUTYPE_LONGNAME:
        found.name = text
    else:
        found.linkname = text
    if found.isdir():
        found.name = found.name.removesuffix("/")
    return found


def refuse_sparse(info: TarInfo, held: dict[str, str]) -> None:
    if info.type == GNUTYPE_SPARSE or any(key.startswith(SPARSE_KEY) for key in held):
        raise NotImplementedError(f"typethon does not read the sparse file {info.name!r} of an archive")


def read_extended(data: bytes, info: TarInfo, shared: inout[dict[str, str]], depth: int) -> TarInfo:
    start = info.offset + BLOCKSIZE
    end = start + rounded(info.size)
    if info.type == XGLTYPE:
        read_records(data[start:end], shared)
        return read_following(data, end, shared, depth)
    held = shared.copy()
    read_records(data[start:end], held)
    found = read_following(data, end, shared, depth)
    refuse_sparse(found, held)
    apply_pax(found, held)
    if "size" in held:
        found.ttw__after = found.offset + BLOCKSIZE if PYTHON >= 313 else found.offset_data
        if found.ttw__has_data():
            found.ttw__after += rounded(pax_integer(held["size"]))
    found.offset = info.offset
    return found


def read_member(data: bytes, at: int, shared: inout[dict[str, str]], depth: int = 0) -> TarInfo:
    info = read_header(data, at, depth == 0)
    if info.type in (GNUTYPE_LONGNAME, GNUTYPE_LONGLINK):
        return read_long(data, info, shared, depth)
    if info.type in (XHDTYPE, XGLTYPE, SOLARIS_XHDTYPE):
        return read_extended(data, info, shared, depth)
    refuse_sparse(info, shared)
    info.offset_data = at + BLOCKSIZE
    info.ttw__after = info.offset_data
    if info.ttw__has_data():
        info.ttw__after += rounded(info.size)
    apply_pax(info, shared)
    if info.isdir():
        info.name = info.name.rstrip("/")
    return info


def member_at(data: bytes, at: int, shared: inout[dict[str, str]]) -> TarInfo | None:
    if at > len(data):
        raise ReadError("unexpected end of data")
    try:
        return read_member(data, at, shared)
    except EOFHeaderError:
        return None
    except EmptyHeaderError:
        if at == 0:
            raise ReadError("empty file") from None
    except SubsequentHeaderError as e:
        raise ReadError(str(e)) from None
    except HeaderError as e:
        if at == 0:
            raise ReadError(str(e)) from None
    return None


def first_problem(data: bytes) -> str:
    shared: dict[str, str] = {}
    try:
        member_at(data, 0, shared)
    except ReadError as e:
        return str(e)
    return ""


def octal(value: int, digits: int) -> bytes:
    if value < 0 or value >= 1 << 3 * (digits - 1):
        raise ValueError("overflow in number field")
    return f"{value:o}".rjust(digits - 1, "0").encode("ascii") + b"\x00"


def ascii_field(text: str, length: int) -> bytes:
    raw = text.encode("ascii", "replace")[:length]
    return raw + b"\x00" * (length - len(raw))


def ustar_block(info: TarInfo, name: str, numbers: list[int]) -> bytes:
    device = info.type in (CHRTYPE, BLKTYPE)
    unused = b"\x00" * 8
    parts = [
        ascii_field(name, 100),
        octal(info.mode & 0o7777, 8),
        octal(numbers[0], 8),
        octal(numbers[1], 8),
        octal(numbers[2], 12),
        octal(numbers[3], 12),
        b" " * 8,
        info.type,
        ascii_field(info.linkname, 100),
        MAGIC,
        ascii_field(info.uname, 32),
        ascii_field(info.gname, 32),
        octal(info.devmajor, 8) if device else unused,
        octal(info.devminor, 8) if device else unused,
        b"\x00" * 167,
    ]
    block = b"".join(parts)
    return block[:148] + octal(checksums(block)[0], 7) + block[155:]


def pax_record(key: str, value: str) -> bytes:
    body = f" {key}={value}\n".encode()
    size = 0
    grown = len(body) + 1
    while grown != size:
        size = grown
        grown = len(body) + len(str(size))
    return str(size).encode("ascii") + body


def pax_blocks(held: dict[str, str]) -> bytes:
    records = b"".join([pax_record(key, value) for key, value in held.items()])
    info = TarInfo("././@PaxHeader")
    info.mode = 0
    info.type = XHDTYPE
    return ustar_block(info, info.name, [0, 0, len(records), 0]) + filled(records)


def header_bytes(info: TarInfo) -> bytes:
    held = info.pax_headers.copy()
    name = info.name
    if info.isdir() and not name.endswith("/"):
        name = f"{name}/"
    texts = [("path", name, 100), ("linkpath", info.linkname, 100)]
    texts += [("uname", info.uname, 32), ("gname", info.gname, 32)]
    for key, text, length in texts:
        if key not in held and (not text.isascii() or len(text) > length):
            held[key] = text
    numbers: list[int] = []
    for key, value, digits in [("uid", info.uid, 8), ("gid", info.gid, 8), ("size", info.size, 12)]:
        fits = 0 <= value < 1 << 3 * (digits - 1)
        numbers.append(value if fits else 0)
        if not fits and key not in held:
            held[key] = str(value)
    stamp = info.mtime
    whole = round(stamp) if isinstance(stamp, float) else stamp
    timely = 0 <= whole < 1 << 33
    numbers.append(whole if timely else 0)
    if (isinstance(stamp, float) or not timely) and "mtime" not in held:
        held["mtime"] = f"{stamp}"
    extended = pax_blocks(held) if len(held) > 0 else b""
    return extended + ustar_block(info, name, numbers)


def type_bits(kind: bytes) -> int:
    bits = {REGTYPE: 8, SYMTYPE: 10, FIFOTYPE: 1, CHRTYPE: 2, DIRTYPE: 4, BLKTYPE: 6}
    return bits.get(kind, 0) << 12 if PYTHON >= 313 else 0


def type_of(mode: int) -> bytes:
    kinds = {8: REGTYPE, 10: SYMTYPE, 1: FIFOTYPE, 2: CHRTYPE, 4: DIRTYPE, 6: BLKTYPE}
    return kinds.get((mode >> 12) & 15, b"")


def whole_seconds(stamp: int | float) -> int:
    return math.floor(stamp) if isinstance(stamp, float) else stamp


def listed(info: TarInfo, verbose: bool) -> str:
    name = f"{info.name}/" if info.isdir() else info.name
    if not verbose:
        return f"{name} "
    owner = info.uname if info.uname != "" else str(info.uid)
    group = info.gname if info.gname != "" else str(info.gid)
    size = f"{info.devmajor},{info.devminor}" if info.ischr() or info.isblk() else str(info.size)
    year, month, day, hour, minute, second = local_time(whole_seconds(info.mtime))
    date = f"{year}-{month:02d}-{day:02d} {hour:02d}:{minute:02d}:{second:02d}"
    shown = f"{permissions(info.mode | type_bits(info.type))} {owner}/{group} {size:>10} {date} {name} "
    if info.issym():
        return f"{shown}-> {info.linkname} "
    if info.islnk():
        return f"{shown}link to {info.linkname} "
    return shown


def refuse_packed(data: bytes) -> None:
    for name, mark in (("bzip2", b"BZh"), ("xz", b"\xfd7zXZ\x00"), ("zstd", b"\x28\xb5\x2f\xfd")):
        if data.startswith(mark):
            raise NotImplementedError(f"typethon reads a plain or gzip archive, and this one is packed with {name}")


def gzip_members(data: bytes) -> tuple[bytes, int]:
    out: list[bytes] = []
    at = 0
    status = 0
    while status == 0 and data[at : at + 2] == GZIP_MARK:
        out.append(ttw__native_fs_zlib_inflate(data, at, 31, -1))
        status = ttw__native_fs_zlib_status()
        at += ttw__native_fs_zlib_used()
        while at < len(data) and data[at] == 0:
            at += 1
    return b"".join(out), status


def unpacked(data: bytes) -> bytes:
    if len(data) > 0 and data[:2] != GZIP_MARK:
        raise ReadError("not a gzip file")
    body, status = gzip_members(data)
    if status == -5:
        raise EOFError("Compressed file ended before the end-of-stream marker was reached")
    if status != 0:
        message = ttw__native_fs_zlib_message()
        raise ReadError(f"zlib error: Error {status} while decompressing data: {message}")
    return body


def recognized(data: bytes) -> bytes:
    refuse_packed(data)
    zipped = data[:2] == GZIP_MARK
    inner = unpacked(data) if zipped else b""
    first = first_problem(inner) if zipped or len(data) == 0 else "not a gzip file"
    if first == "":
        return inner
    last = first_problem(data)
    if last == "":
        return data
    out = [f"- method gz: ReadError({first!r})", "- method bz2: ReadError('not a bzip2 file')"]
    out.append("- method xz: ReadError('not an lzma file')")
    if PYTHON >= 314:
        out.append("- method zst: ReadError('not a zstd file')")
    out.append(f"- method tar: ReadError({last!r})")
    raise ReadError("file could not be opened successfully:\n" + "\n".join(out))


def holds_tar(data: bytes) -> bool:
    refuse_packed(data)
    if data[:2] == GZIP_MARK and first_problem(gzip_members(data)[0]) == "":
        return True
    return first_problem(data) == ""


def gzip_label(path: str) -> bytes:
    name = path.rpartition("/")[2]
    try:
        return name.encode("latin-1").removesuffix(b".gz")
    except UnicodeEncodeError:
        return b""


def zipped_bytes(body: bytes, level: int, label: bytes) -> bytes:
    named = len(label) > 0
    speed = b"\x02" if level == 9 else b"\x04" if level == 1 else b"\x00"
    stamp = packed([(ttw__native_fs_clock(), 4)])
    head = GZIP_MARK + b"\x08" + (b"\x08" if named else b"\x00") + stamp + speed + b"\xff"
    check = ttw__native_fs_zlib_crc32(body, 0)
    tail = packed([(check, 4), (len(body) & 0xFFFFFFFF, 4)])
    return head + (label + b"\x00" if named else b"") + ttw__native_fs_zlib_deflate(body, level, -15) + tail


def absolute(path: str) -> str:
    return normal(path if path.startswith("/") else f"{ttw__native_fs_getcwd()}/{path}")


def split_mode(mode: str) -> tuple[str, str]:
    if mode == "r" or mode == "r:*":
        return "r", "*"
    if mode in ("a", "w", "x"):
        return mode, "tar"
    if "|" in mode:
        raise NotImplementedError(f"typethon has no stream modes; write {mode.replace('|', ':')!r}")
    kind, colon, packing = mode.partition(":")
    if colon == "":
        raise ValueError("undiscernible mode")
    kind = "r" if kind == "" else kind
    packing = "tar" if packing == "" else packing
    if packing in ("bz2", "xz") or (packing == "zst" and PYTHON >= 314):
        raise NotImplementedError(f"typethon reads and writes a plain or gzip archive, not {packing}")
    if packing != "gz" and packing != "tar":
        raise CompressionError(f"unknown compression type {packing!r}")
    if packing == "gz" and kind not in ("r", "w", "x"):
        raise ValueError("mode must be 'r', 'w' or 'x'")
    return kind, packing
