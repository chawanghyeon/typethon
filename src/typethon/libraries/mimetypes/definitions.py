from __future__ import annotations

from typing import Final, Self

from typethon import inout

PYTHON: Final = 311
STRICT_TYPES: Final = ""
COMMON_TYPES: Final = ""
SUFFIXES: Final = ""
ENCODINGS: Final = ""
KNOWN_FILES: Final = ""
PARAMETER_SCHEMES: Final = ""
CONTROLS: Final = (
    "\x00\x01\x02\x03\x04\x05\x06\x07\x08\t\n\x0b\x0c\r\x0e\x0f"
    "\x10\x11\x12\x13\x14\x15\x16\x17\x18\x19\x1a\x1b\x1c\x1d\x1e\x1f "
)


def table_of(text: str) -> dict[str, str]:
    found: dict[str, str] = {}
    for row in text.split("\n"):
        key, _, value = row.partition(" ")
        found[key] = value
    return found


def split_extension(path: str) -> tuple[str, str]:
    start = path.rfind("/") + 1
    dot = path.rfind(".")
    if dot <= start or path[start:dot].strip(".") == "":
        return path, ""
    return path[:dot], path[dot:]


def names_scheme(text: str) -> bool:
    if text == "" or not (text[0].isascii() and text[0].isalpha()):
        return False
    return all(c.isascii() and (c.isalnum() or c in "+-.") for c in text)


def after_host(url: str) -> str:
    if not url.startswith("//"):
        return url
    end = 2
    for c in url[2:]:
        if c in "/?#":
            break
        end += 1
    if ("[" in url[:end]) != ("]" in url[:end]):
        raise ValueError("Invalid IPv6 URL")
    return url[end:]


def url_parts(url: str) -> tuple[str, str]:
    text = url.lstrip(CONTROLS).replace("\t", "").replace("\r", "").replace("\n", "")
    head, colon, tail = text.partition(":")
    named = colon != "" and names_scheme(head)
    scheme = head.lower() if named else ""
    path = after_host(tail if named else text).partition("#")[0].partition("?")[0]
    if scheme in PARAMETER_SCHEMES.split("\n"):
        cut = path.find(";", path.rfind("/") + 1)
        return scheme, path if cut < 0 else path[:cut]
    return scheme, path


def data_type(path: str) -> str | None:
    head, comma, _ = path.partition(",")
    if comma == "":
        return None
    kind = head.partition(";")[0]
    if "=" in kind or "/" not in kind:
        return "text/plain"
    return kind


def note_extension(table: inout[dict[str, list[str]]], type: str, ext: str) -> None:
    if type not in table:
        table[type] = []
    if ext not in table[type]:
        table[type].append(ext)


class MimeTypes:
    def __init__(self, filenames: list[str] | None = None, strict: bool = True) -> None:
        self.encodings_map: dict[str, str] = table_of(ENCODINGS)
        self.suffix_map: dict[str, str] = table_of(SUFFIXES)
        self.ttw__strict_types: dict[str, str] = {}
        self.ttw__common_types: dict[str, str] = {}
        self.ttw__strict_extensions: dict[str, list[str]] = {}
        self.ttw__common_extensions: dict[str, list[str]] = {}
        self.ttw__add_rows(STRICT_TYPES, True)
        self.ttw__add_rows(COMMON_TYPES, False)
        if filenames is not None:
            for name in filenames:
                self.read(name, strict)

    def ttw__add_rows(self: inout[Self], text: str, strict: bool) -> None:
        for row in text.split("\n"):
            ext, _, type = row.partition(" ")
            self.add_type(type, ext, strict)

    def add_type(self: inout[Self], type: str, ext: str, strict: bool = True) -> None:
        if type == "" and PYTHON >= 312:
            return
        if strict:
            self.ttw__strict_types[ext] = type
            note_extension(self.ttw__strict_extensions, type, ext)
        else:
            self.ttw__common_types[ext] = type
            note_extension(self.ttw__common_extensions, type, ext)

    def ttw__type_of(self, ext: str, strict: bool) -> str | None:
        if strict or ext in self.ttw__strict_types:
            return self.ttw__strict_types.get(ext)
        return self.ttw__common_types.get(ext)

    def guess_type(self, url: str, strict: bool = True) -> tuple[str | None, str | None]:
        scheme, path = url_parts(url)
        if scheme == "data":
            return data_type(path), None
        return self.guess_file_type(path if len(scheme) > 1 else url, strict=strict)

    def guess_file_type(self, path: str, *, strict: bool = True) -> tuple[str | None, str | None]:
        base, ext = split_extension(path)
        while ext.lower() in self.suffix_map:
            base, ext = split_extension(base + self.suffix_map[ext.lower()])
        if ext not in self.encodings_map:
            return self.ttw__type_of(ext.lower(), strict), None
        return self.ttw__type_of(split_extension(base)[1].lower(), strict), self.encodings_map[ext]

    def guess_all_extensions(self, type: str, strict: bool = True) -> list[str]:
        kind = type.lower()
        found: list[str] = []
        if kind in self.ttw__strict_extensions:
            found = self.ttw__strict_extensions[kind].copy()
        if not strict and kind in self.ttw__common_extensions:
            for ext in self.ttw__common_extensions[kind]:
                if ext not in found:
                    found.append(ext)
        return found

    def guess_extension(self, type: str, strict: bool = True) -> str | None:
        found = self.guess_all_extensions(type, strict)
        return found[0] if found else None

    def ttw__add_line(self: inout[Self], line: str, strict: bool) -> None:
        words: list[str] = []
        for word in line.split():
            if word.startswith("#"):
                break
            words.append(word)
        for suffix in words[1:]:
            self.add_type(words[0], "." + suffix, strict)

    def read(self: inout[Self], filename: str, strict: bool = True) -> None:
        with open(filename, encoding="utf-8") as fp:
            for line in fp:
                self.ttw__add_line(line, strict)

    def ttw__read_known(self: inout[Self]) -> None:
        for path in KNOWN_FILES.split("\n"):
            if ttw__native_fs_kind(path, True) == 1:
                self.read(path)


SHARED: list[MimeTypes] = []


def read_known_files() -> None:
    if not SHARED:
        types = MimeTypes()
        types.ttw__read_known()
        SHARED.append(types)


def guess_type(url: str, strict: bool = True) -> tuple[str | None, str | None]:
    read_known_files()
    return SHARED[0].guess_type(url, strict)


def guess_file_type(path: str, *, strict: bool = True) -> tuple[str | None, str | None]:
    read_known_files()
    return SHARED[0].guess_file_type(path, strict=strict)


def guess_all_extensions(type: str, strict: bool = True) -> list[str]:
    read_known_files()
    return SHARED[0].guess_all_extensions(type, strict)


def guess_extension(type: str, strict: bool = True) -> str | None:
    read_known_files()
    return SHARED[0].guess_extension(type, strict)


def add_type(type: str, ext: str, strict: bool = True) -> None:
    read_known_files()
    SHARED[0].add_type(type, ext, strict)


__all__ = [
    "MimeTypes",
    "add_type",
    "guess_all_extensions",
    "guess_extension",
    "guess_file_type",
    "guess_type",
]
