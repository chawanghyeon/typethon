from __future__ import annotations

from typing import Final

PYTHON: int = 0
OLD_PAGE: str = ""
ZIP_STORED: Final = 0
ZIP_DEFLATED: Final = 8
ZIP_BZIP2: Final = 12
ZIP_LZMA: Final = 14
LIMIT: Final = 2147483647
TOP: Final = 4294967295
MOST: Final = 65535
BLOCK: Final = 4096
UTF8_NAME: Final = 0x800
FILE_MARK: Final = b"PK\x03\x04"
ENTRY_MARK: Final = b"PK\x01\x02"
END_MARK: Final = b"PK\x05\x06"
WIDE_MARK: Final = b"PK\x06\x06"
LOCATOR_MARK: Final = b"PK\x06\x07"


class BadZipFile(Exception):
    pass


class LargeZipFile(Exception):
    pass


class BadZipfile(Exception):
    pass


class error(Exception):
    pass


class zlib_error(Exception):
    pass


class struct_error(Exception):
    pass


def number(data: bytes, at: int, size: int) -> int:
    return int.from_bytes(data[at : at + size], "little")


def wide_number(data: bytes, at: int) -> int:
    return number(data, at, 4) + (min(number(data, at + 4, 4), 1 << 29) << 32)


def misfit(value: int, size: int) -> str:
    if size <= 2:
        old, new, most = ("ubyte", "'B'", 255) if size == 1 else ("ushort", "'H'", 65535)
        name = old if PYTHON < 312 else new
        return f"{name} format requires 0 <= number <= {most}"
    if value < 0 and PYTHON < 312:
        return "argument out of range"
    return "'L' format requires 0 <= number <= 4294967295"


def packed(values: list[tuple[int, int]]) -> bytes:
    out: list[int] = []
    for value, size in values:
        left = value
        for _ in range(size):
            out.append(left & 255)
            left >>= 8
        if left != 0:
            raise struct_error(misfit(value, size))
    return bytes(out)


def old_text(raw: bytes) -> str:
    if raw.isascii():
        return raw.decode("ascii")
    return "".join([chr(b) if b < 128 else OLD_PAGE[b - 128] for b in raw])


def old_bytes(text: str) -> bytes | None:
    out: list[int] = []
    for ch in text:
        place = ord(ch) if ord(ch) < 128 else 128 + OLD_PAGE.find(ch)
        if place == 127 and ch != "\x7f":
            return None
        out.append(place)
    return bytes(out)


def entry_name(raw: bytes, flags: int) -> str:
    return raw.decode("utf-8") if flags & UTF8_NAME != 0 else old_text(raw)


def until_null(name: str) -> str:
    return name.partition("\0")[0]


def normal(path: str) -> str:
    lead = "/" if path.startswith("/") else ""
    if path.startswith("//") and not path.startswith("///"):
        lead = "//"
    kept: list[str] = []
    for part in path.split("/"):
        if part in ("", "."):
            continue
        climbs = lead == "" and (len(kept) == 0 or kept[-1] == "..")
        if part != ".." or climbs:
            kept.append(part)
        elif len(kept) > 0:
            kept.pop()
    whole = lead + "/".join(kept)
    return "." if whole == "" else whole


def make_folders(path: str) -> None:
    if path == "" or ttw__native_fs_kind(path, True) != 0:
        return
    make_folders(path.rpartition("/")[0])
    ttw__native_fs_mkdir(path, 0o777)


def local_time(secs: int) -> tuple[int, int, int, int, int, int]:
    return (
        ttw__native_fs_local_part(secs, 0),
        ttw__native_fs_local_part(secs, 1),
        ttw__native_fs_local_part(secs, 2),
        ttw__native_fs_local_part(secs, 3),
        ttw__native_fs_local_part(secs, 4),
        ttw__native_fs_local_part(secs, 5),
    )


def utc_time(secs: int) -> tuple[int, int, int, int, int, int]:
    days = secs // 86400 + 719468
    era = days // 146097
    day_of_era = days - era * 146097
    year_of_era = (day_of_era - day_of_era // 1460 + day_of_era // 36524 - day_of_era // 146096) // 365
    day_of_year = day_of_era - (365 * year_of_era + year_of_era // 4 - year_of_era // 100)
    shifted = (5 * day_of_year + 2) // 153
    day = day_of_year - (153 * shifted + 2) // 5 + 1
    month = shifted + 3 if shifted < 10 else shifted - 9
    year = year_of_era + era * 400 + (1 if month <= 2 else 0)
    rest = secs % 86400
    return (year, month, day, rest // 3600, rest // 60 % 60, rest % 60)


def writing_time() -> tuple[int, int, int, int, int, int]:
    fixed = ttw__native_fs_env("SOURCE_DATE_EPOCH") if PYTHON >= 314 else ""
    return local_time(ttw__native_fs_clock()) if fixed == "" else utc_time(int(fixed))


def method_name(kind: int) -> str:
    names = {0: "store", 1: "shrink", 6: "implode", 7: "tokenize", 8: "deflate", 9: "deflate64", 10: "implode"}
    others = {12: "bzip2", 14: "lzma", 18: "terse", 19: "lz77", 97: "wavpack", 98: "ppmd"}
    if 2 <= kind <= 5:
        return "reduce"
    if kind == 93 and PYTHON >= 314:
        return "zstd"
    return names.get(kind, others.get(kind, str(kind)))


def permissions(mode: int) -> str:
    kinds = {1: "p", 2: "c", 4: "d", 6: "b", 8: "-", 10: "l", 12: "s"}
    out: list[str] = [kinds.get(mode >> 12, "?")]
    for shift, special, letter in ((6, 0o4000, "s"), (3, 0o2000, "s"), (0, 0o1000, "t")):
        bits = mode >> shift
        out.append("r" if bits & 4 != 0 else "-")
        out.append("w" if bits & 2 != 0 else "-")
        runs = bits & 1 != 0
        if mode & special != 0:
            out.append(letter if runs else letter.upper())
        else:
            out.append("x" if runs else "-")
    return "".join(out)


def check_method(kind: int) -> None:
    if kind in (ZIP_BZIP2, ZIP_LZMA) or (kind == 93 and PYTHON >= 314):
        raise NotImplementedError(f"typethon packs and unpacks ZIP_STORED and ZIP_DEFLATED, not {method_name(kind)}")
    if kind != ZIP_STORED and kind != ZIP_DEFLATED:
        raise NotImplementedError("That compression method is not supported")


def squeezed(content: bytes, kind: int, level: int | None) -> bytes:
    if kind == ZIP_STORED:
        return content
    chosen = -1 if level is None else level
    if chosen < -1 or chosen > 9:
        raise ValueError("Invalid initialization option")
    return ttw__native_fs_zlib_deflate(content, chosen, -15)


def dos_date(stamp: tuple[int, int, int, int, int, int]) -> int:
    return (stamp[0] - 1980) << 9 | stamp[1] << 5 | stamp[2]


def dos_time(stamp: tuple[int, int, int, int, int, int]) -> int:
    return stamp[3] << 11 | stamp[4] << 5 | stamp[5] // 2


def wide_field(field: bytes, at: int, name: str) -> int:
    if len(field) < at + 8:
        raise BadZipFile(f"Corrupt zip64 extra field. {name} not found.")
    return wide_number(field, at)


def without_wide(extra: bytes) -> bytes:
    out: list[bytes] = []
    at = 0
    while at + 4 <= len(extra):
        size = 4 + number(extra, at + 2, 2)
        if number(extra, at, 2) != 1:
            out.append(extra[at : at + size])
        at += size
    out.append(extra[at:])
    return b"".join(out)
