from collections.abc import Mapping
from functools import cache
from importlib.resources import files
from string import Template

RUNTIME = (
    "core/core.h",
    "core/exceptions.h",
    "core/memory.h",
    "objects/str.h",
    "core/hash.h",
    "core/index.h",
    "objects/str_methods.h",
    "core/arith.h",
    "core/math_funcs.h",
    "core/builtins.h",
    "objects/search.h",
    "objects/format.h",
    "objects/format_spec.h",
    "objects/bytes.h",
    "system/file.h",
)
ASYNC = ("aio/tasks.h", "aio/pool.h", "aio/loop.h", "aio/coroutines.h", "aio/sockets.h")
EXTENSION = "core/extension.h"
UNICODE = "objects/unicode.h"
TEMPLATES = ("objects/list.h", "objects/set.h")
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
