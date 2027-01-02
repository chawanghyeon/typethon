import os
from typing import Self

from typethon import borrow, inout
from urllib.parse import urlparse

__all__ = [
    "MimeTypes",
    "add_type",
    "guess_all_extensions",
    "guess_extension",
    "guess_file_type",
    "guess_type",
    "init",
]
__lacks__ = {
    "types_map": "call `mimetypes.guess_file_type(\"name\" + ext)[0]`",
    "common_types": "call `mimetypes.guess_file_type(\"name\" + ext, strict=False)[0]`",
    "encodings_map": "call `mimetypes.guess_file_type(name)[1]`",
    "suffix_map": "call `mimetypes.guess_file_type(name)`",
    "knownfiles": "pass the files to `mimetypes.MimeTypes([...])`",
    "inited": "the tables are read at the first question",
    "read_mime_types": "write `mimetypes.MimeTypes([path])`",
}

SUFFIXES: dict[str, str] = {
    ".svgz": ".svg.gz",
    ".tgz": ".tar.gz",
    ".taz": ".tar.gz",
    ".tz": ".tar.gz",
    ".tbz2": ".tar.bz2",
    ".txz": ".tar.xz",
}

ENCODINGS: dict[str, str] = {
    ".gz": "gzip",
    ".Z": "compress",
    ".bz2": "bzip2",
    ".xz": "xz",
    ".br": "br",
}

STRICT: dict[str, str] = {
    ".js": "text/javascript",
    ".mjs": "text/javascript",
    ".epub": "application/epub+zip",
    ".gz": "application/gzip",
    ".json": "application/json",
    ".webmanifest": "application/manifest+json",
    ".doc": "application/msword",
    ".dot": "application/msword",
    ".wiz": "application/msword",
    ".nq": "application/n-quads",
    ".nt": "application/n-triples",
    ".bin": "application/octet-stream",
    ".a": "application/octet-stream",
    ".dll": "application/octet-stream",
    ".exe": "application/octet-stream",
    ".o": "application/octet-stream",
    ".obj": "application/octet-stream",
    ".so": "application/octet-stream",
    ".oda": "application/oda",
    ".ogx": "application/ogg",
    ".pdf": "application/pdf",
    ".p7c": "application/pkcs7-mime",
    ".ps": "application/postscript",
    ".ai": "application/postscript",
    ".eps": "application/postscript",
    ".trig": "application/trig",
    ".m3u": "application/vnd.apple.mpegurl",
    ".m3u8": "application/vnd.apple.mpegurl",
    ".xls": "application/vnd.ms-excel",
    ".xlb": "application/vnd.ms-excel",
    ".eot": "application/vnd.ms-fontobject",
    ".ppt": "application/vnd.ms-powerpoint",
    ".pot": "application/vnd.ms-powerpoint",
    ".ppa": "application/vnd.ms-powerpoint",
    ".pps": "application/vnd.ms-powerpoint",
    ".pwz": "application/vnd.ms-powerpoint",
    ".odg": "application/vnd.oasis.opendocument.graphics",
    ".odp": "application/vnd.oasis.opendocument.presentation",
    ".ods": "application/vnd.oasis.opendocument.spreadsheet",
    ".odt": "application/vnd.oasis.opendocument.text",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".rar": "application/vnd.rar",
    ".wasm": "application/wasm",
    ".7z": "application/x-7z-compressed",
    ".bcpio": "application/x-bcpio",
    ".cpio": "application/x-cpio",
    ".csh": "application/x-csh",
    ".deb": "application/x-debian-package",
    ".dvi": "application/x-dvi",
    ".gtar": "application/x-gtar",
    ".hdf": "application/x-hdf",
    ".h5": "application/x-hdf5",
    ".latex": "application/x-latex",
    ".mif": "application/x-mif",
    ".cdf": "application/x-netcdf",
    ".nc": "application/x-netcdf",
    ".p12": "application/x-pkcs12",
    ".php": "application/x-httpd-php",
    ".pfx": "application/x-pkcs12",
    ".ram": "application/x-pn-realaudio",
    ".pyc": "application/x-python-code",
    ".pyo": "application/x-python-code",
    ".rpm": "application/x-rpm",
    ".sh": "application/x-sh",
    ".shar": "application/x-shar",
    ".swf": "application/x-shockwave-flash",
    ".sv4cpio": "application/x-sv4cpio",
    ".sv4crc": "application/x-sv4crc",
    ".tar": "application/x-tar",
    ".tcl": "application/x-tcl",
    ".tex": "application/x-tex",
    ".texi": "application/x-texinfo",
    ".texinfo": "application/x-texinfo",
    ".roff": "application/x-troff",
    ".t": "application/x-troff",
    ".tr": "application/x-troff",
    ".man": "application/x-troff-man",
    ".me": "application/x-troff-me",
    ".ms": "application/x-troff-ms",
    ".ustar": "application/x-ustar",
    ".src": "application/x-wais-source",
    ".xsl": "application/xml",
    ".rdf": "application/xml",
    ".wsdl": "application/xml",
    ".xpdl": "application/xml",
    ".yaml": "application/yaml",
    ".yml": "application/yaml",
    ".zip": "application/zip",
    ".3gp": "audio/3gpp",
    ".3gpp": "audio/3gpp",
    ".3g2": "audio/3gpp2",
    ".3gpp2": "audio/3gpp2",
    ".aac": "audio/aac",
    ".adts": "audio/aac",
    ".loas": "audio/aac",
    ".ass": "audio/aac",
    ".au": "audio/basic",
    ".snd": "audio/basic",
    ".flac": "audio/flac",
    ".mka": "audio/matroska",
    ".m4a": "audio/mp4",
    ".mp3": "audio/mpeg",
    ".mp2": "audio/mpeg",
    ".ogg": "audio/ogg",
    ".opus": "audio/opus",
    ".aif": "audio/x-aiff",
    ".aifc": "audio/x-aiff",
    ".aiff": "audio/x-aiff",
    ".ra": "audio/x-pn-realaudio",
    ".wav": "audio/vnd.wave",
    ".otf": "font/otf",
    ".ttf": "font/ttf",
    ".weba": "audio/webm",
    ".woff": "font/woff",
    ".woff2": "font/woff2",
    ".avif": "image/avif",
    ".bmp": "image/bmp",
    ".emf": "image/emf",
    ".fits": "image/fits",
    ".g3": "image/g3fax",
    ".gif": "image/gif",
    ".ief": "image/ief",
    ".jp2": "image/jp2",
    ".jpg": "image/jpeg",
    ".jpe": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".jpm": "image/jpm",
    ".jpx": "image/jpx",
    ".heic": "image/heic",
    ".heif": "image/heif",
    ".png": "image/png",
    ".svg": "image/svg+xml",
    ".t38": "image/t38",
    ".tiff": "image/tiff",
    ".tif": "image/tiff",
    ".tfx": "image/tiff-fx",
    ".ico": "image/vnd.microsoft.icon",
    ".webp": "image/webp",
    ".wmf": "image/wmf",
    ".ras": "image/x-cmu-raster",
    ".pnm": "image/x-portable-anymap",
    ".pbm": "image/x-portable-bitmap",
    ".pgm": "image/x-portable-graymap",
    ".ppm": "image/x-portable-pixmap",
    ".rgb": "image/x-rgb",
    ".xbm": "image/x-xbitmap",
    ".xpm": "image/x-xpixmap",
    ".xwd": "image/x-xwindowdump",
    ".eml": "message/rfc822",
    ".mht": "message/rfc822",
    ".mhtml": "message/rfc822",
    ".nws": "message/rfc822",
    ".gltf": "model/gltf+json",
    ".glb": "model/gltf-binary",
    ".stl": "model/stl",
    ".css": "text/css",
    ".csv": "text/csv",
    ".html": "text/html",
    ".htm": "text/html",
    ".md": "text/markdown",
    ".markdown": "text/markdown",
    ".n3": "text/n3",
    ".txt": "text/plain",
    ".bat": "text/plain",
    ".c": "text/plain",
    ".h": "text/plain",
    ".ksh": "text/plain",
    ".pl": "text/plain",
    ".srt": "text/plain",
    ".rtx": "text/richtext",
    ".rtf": "text/rtf",
    ".tsv": "text/tab-separated-values",
    ".vtt": "text/vtt",
    ".py": "text/x-python",
    ".rst": "text/x-rst",
    ".etx": "text/x-setext",
    ".sgm": "text/x-sgml",
    ".sgml": "text/x-sgml",
    ".vcf": "text/x-vcard",
    ".xml": "text/xml",
    ".mkv": "video/matroska",
    ".mk3d": "video/matroska-3d",
    ".mp4": "video/mp4",
    ".mpeg": "video/mpeg",
    ".m1v": "video/mpeg",
    ".mpa": "video/mpeg",
    ".mpe": "video/mpeg",
    ".mpg": "video/mpeg",
    ".ogv": "video/ogg",
    ".mov": "video/quicktime",
    ".qt": "video/quicktime",
    ".webm": "video/webm",
    ".avi": "video/vnd.avi",
    ".m4v": "video/x-m4v",
    ".wmv": "video/x-ms-wmv",
    ".movie": "video/x-sgi-movie",
}

COMMON: dict[str, str] = {
    ".rtf": "application/rtf",
    ".apk": "application/vnd.android.package-archive",
    ".midi": "audio/midi",
    ".mid": "audio/midi",
    ".jpg": "image/jpg",
    ".pict": "image/pict",
    ".pct": "image/pict",
    ".pic": "image/pict",
    ".xul": "text/xul",
}

KNOWN_FILES: list[str] = [
    "/etc/mime.types",
    "/etc/httpd/mime.types",
    "/etc/httpd/conf/mime.types",
    "/etc/apache/mime.types",
    "/etc/apache2/mime.types",
    "/usr/local/etc/httpd/conf/mime.types",
    "/usr/local/lib/netscape/mime.types",
    "/usr/local/etc/httpd/conf/mime.types",
    "/usr/local/etc/mime.types",
]


def extension_of(path: str) -> tuple[str, str]:
    start = path.rfind("/") + 1
    dot = path.rfind(".")
    if dot <= start or not path[start:dot].strip("."):
        return path, ""
    return path[:dot], path[dot:]


def type_of_data(path: str) -> str | None:
    head, comma, _ = path.partition(",")
    if not comma:
        return None
    kind = head.partition(";")[0]
    return "text/plain" if "=" in kind or "/" not in kind else kind


class Table:
    def __init__(self) -> None:
        self.types: dict[str, str] = {}
        self.extensions: dict[str, list[str]] = {}

    def add(self: inout[Self], kind: str, ext: str) -> None:
        self.types[ext] = kind
        known = self.extensions.setdefault(kind, [])
        if ext not in known:
            known.append(ext)


class MimeTypes:
    encodings_map: dict[str, str]
    suffix_map: dict[str, str]

    def __init__(self, filenames: list[str] | tuple[()] = (), strict: bool = True) -> None:
        self.encodings_map = ENCODINGS.copy()
        self.suffix_map = SUFFIXES.copy()
        self.__strict: Table = Table()
        self.__common: Table = Table()
        for ext, kind in STRICT.items():
            self.__strict.add(kind, ext)
        for ext, kind in COMMON.items():
            self.__common.add(kind, ext)
        if isinstance(filenames, list):
            for name in filenames:
                self.read(name, strict)

    def add_type(self: inout[Self], type: str, ext: str, strict: bool = True) -> None:
        if not type:
            return
        if strict:
            self.__strict.add(type, ext)
        else:
            self.__common.add(type, ext)

    @inner
    def type_of(self, ext: str, strict: bool) -> str | None:
        found = self.__strict.types.get(ext)
        return found if strict or found is not None else self.__common.types.get(ext)

    def guess_type(self, url: AnyPath, strict: bool = True) -> tuple[str | None, str | None]:
        text = fspath(url)
        parts = urlparse(text)
        if parts.scheme == "data":
            return type_of_data(parts.path), None
        return self.guess_file_type(parts.path if len(parts.scheme) > 1 else text, strict=strict)

    def guess_file_type(
        self, path: AnyPath, *, strict: bool = True
    ) -> tuple[str | None, str | None]:
        base, ext = extension_of(fspath(path))
        while ext.lower() in self.suffix_map:
            base, ext = extension_of(base + self.suffix_map[ext.lower()])
        encoding = self.encodings_map.get(ext)
        if encoding is not None:
            ext = extension_of(base)[1]
        return self.type_of(ext.lower(), strict), encoding

    def guess_all_extensions(self, type: str, strict: bool = True) -> list[str]:
        kind = type.lower()
        found = self.__strict.extensions.get(kind, []).copy()
        if not strict:
            for ext in self.__common.extensions.get(kind, []):
                if ext not in found:
                    found.append(ext)
        return found

    def guess_extension(self, type: str, strict: bool = True) -> str | None:
        found = self.guess_all_extensions(type, strict)
        return found[0] if found else None

    def read(self: inout[Self], filename: str, strict: bool = True) -> None:
        with open(filename, encoding="utf-8") as file:
            for line in file:
                words = line.partition("#")[0].split()
                for suffix in words[1:]:
                    self.add_type(words[0], "." + suffix, strict)


class Shared:
    def __init__(self) -> None:
        self.table: MimeTypes | None = None


SHARED: Shared = Shared()


def shared() -> borrow[MimeTypes]:
    global SHARED
    if SHARED.table is None:
        init()
    table = SHARED.table
    assert table is not None
    return table


def init(files: list[str] | None = None) -> None:
    global SHARED
    made = MimeTypes()
    for path in files or KNOWN_FILES:
        if os.path.isfile(path):
            made.read(path)
    SHARED.table = made


def add_type(type: str, ext: str, strict: bool = True) -> None:
    shared().add_type(type, ext, strict)


def guess_type(url: AnyPath, strict: bool = True) -> tuple[str | None, str | None]:
    return shared().guess_type(url, strict)


def guess_file_type(path: AnyPath, *, strict: bool = True) -> tuple[str | None, str | None]:
    return shared().guess_file_type(path, strict=strict)


def guess_all_extensions(type: str, strict: bool = True) -> list[str]:
    return shared().guess_all_extensions(type, strict)


def guess_extension(type: str, strict: bool = True) -> str | None:
    return shared().guess_extension(type, strict)
