import mimetypes
import urllib.parse

from typethon.middle.library import Library, defined_in

TABLES = vars(mimetypes)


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
    since={"guess_file_type": (3, 13)},
)
