import mimetypes
import urllib.parse

from typethon.middle.library import Library, Refusal, defined_in

TABLES = vars(mimetypes)
FILE_TYPE = "guess_file_type"


def rows(name: str) -> str:
    return "\n".join(f"{key} {value}" for key, value in TABLES[name].items())


LIBRARY = Library(
    "mimetypes",
    sources=defined_in("mimetypes"),
    host={
        "STRICT_TYPES": rows("_types_map_default"),
        "COMMON_TYPES": rows("_common_types_default"),
        "SUFFIXES": rows("_suffix_map_default"),
        "ENCODINGS": rows("_encodings_map_default"),
        "KNOWN_FILES": "\n".join(map(str, mimetypes.knownfiles)),
        "PARAMETER_SCHEMES": "\n".join(filter(None, urllib.parse.uses_params)),
    },
    since={FILE_TYPE: (3, 13)},
    refused={
        f"mimetypes.{FILE_TYPE}": Refusal(
            f"`mimetypes.{FILE_TYPE}` is new in Python 3.13, and an older Python compiles this program",
            "write `mimetypes.guess_type(path)`, which takes a path too, or compile with Python 3.13",
        )
    },
)
