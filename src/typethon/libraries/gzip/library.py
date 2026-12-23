import gzip
import inspect

from typethon.middle.library import Library, defined_in
from typethon.syntax.astutil import has_keyword

LIBRARY = Library(
    "gzip",
    sources=defined_in("gzip"),
    host={
        "SYSTEM_BYTE": int(gzip.compress(b"", mtime=0)[9] != 255),
        "STAMPED": int(inspect.signature(gzip.compress).parameters["mtime"].default is None),
    },
    same_as={"error": ("zlib", "error")},
    overloads={"compress": (("compress_plain", lambda c: not has_keyword(c, "mtime")),)},
)
