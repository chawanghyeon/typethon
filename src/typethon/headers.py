from collections.abc import Mapping
from functools import cache
from importlib.resources import files
from string import Template

RUNTIME = (
    "core.h",
    "exceptions.h",
    "memory.h",
    "str.h",
    "hash.h",
    "index.h",
    "str_methods.h",
    "arith.h",
    "math_funcs.h",
    "builtins.h",
    "search.h",
    "format.h",
    "bytes.h",
    "file.h",
)
ASYNC = ("tasks.h", "pool.h", "loop.h", "coroutines.h")
EXTENSION = "extension.h"
UNICODE = "unicode.h"
JSON = "json.h"
VALIDATE = "validate.h"
MODELS = "models.h"
TEMPLATES = ("list.h", "set.h")
HTTP = ("url.h", "http.h")
WEB = ("form.h", "web.h")
HEADERS = (*RUNTIME, *ASYNC, EXTENSION, UNICODE, JSON, VALIDATE, MODELS, *HTTP, *WEB, *TEMPLATES)
SECTION = "//// "


def header(name: str) -> str:
    return files("typethon").joinpath("runtime", name).read_text()


@cache
def sections(name: str) -> dict[str, Template]:
    parts = (part.partition("\n") for part in header(name).split(SECTION)[1:])
    return {title: Template(body) for title, _, body in parts}


def instantiate(name: str, section: str, values: Mapping[str, str]) -> list[str]:
    lines = [line for line in sections(name)[section].substitute(values).splitlines() if line.strip()]
    starts = [i for i, line in enumerate(lines) if line.startswith("static ")]
    return ["\n".join(lines[a:b]) for a, b in zip(starts, [*starts[1:], len(lines)], strict=True)]
