import gzip
import inspect

from typethon.libraries.gzip.forms import FILE, MODULE, OPEN, reads_buffer, reads_path, reads_text
from typethon.middle.library import Library, Phase, Stage, defined_in
from typethon.syntax.calls import has_keyword
from typethon.syntax.import_forms import unfold_imports

LIBRARY = Library(
    MODULE,
    sources=defined_in(MODULE),
    host={
        "SYSTEM_BYTE": int(gzip.compress(b"", mtime=0)[9] != 255),
        "STAMPED": int(inspect.signature(gzip.compress).parameters["mtime"].default is None),
        "OWN_HEADER": int(gzip.compress(b"", 0, mtime=1)[8] == 0),
    },
    same_as={
        "error": ("zlib", "error"),
        "struct_error": ("struct", "error"),
        **{name: ("io", name) for name in ("BinaryIO", "TextIO", "byte_lines", "text_lines")},
    },
    overloads={
        "compress": (("compress_plain", lambda c: not has_keyword(c, "mtime")),),
        OPEN: ((f"{OPEN}__text", reads_text),),
        FILE: ((f"{FILE}__from_buffer", reads_buffer), (f"{FILE}__of_path", reads_path)),
    },
    stages=(Stage(Phase.NAMED, lambda tree, given: unfold_imports(tree, MODULE, (OPEN,), given.errors)),),
)
