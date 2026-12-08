from importlib.resources import files

RUNTIME = (
    "core.h",
    "exceptions.h",
    "memory.h",
    "str.h",
    "hash.h",
    "index.h",
    "str_methods.h",
    "arith.h",
    "builtins.h",
    "search.h",
    "format.h",
)
EXTENSION = "extension.h"
UNICODE = "unicode.h"
HEADERS = (*RUNTIME, EXTENSION, UNICODE)


def header(name: str) -> str:
    return files("typethon").joinpath("runtime", name).read_text()
