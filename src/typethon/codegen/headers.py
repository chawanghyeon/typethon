from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from functools import cache
from importlib.resources import files
from string import Template

from typethon.middle.library import ErrorNumber, Header, Part

RUNTIME = (
    "core/core.h",
    "core/utf8.h",
    "core/exceptions.h",
    "core/exception_groups.h",
    "core/heap.h",
    "core/memory.h",
    "core/trace.h",
    "core/waiting.h",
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
    "objects/template.h",
    "objects/bytes.h",
    "system/outside.h",
    "system/sinks.h",
    "system/file.h",
)
ASYNC = ("aio/tasks.h", "aio/pool.h", "aio/loop.h", "aio/coroutines.h")
EXTENSION = (
    "core/python_walk.h",
    "core/extension_errors.h",
    "core/extension_traces.h",
    "core/python_sets.h",
    "core/python_arguments.h",
    "core/extension.h",
)
SHELLS = "core/python_shells.h"
OWN_LOOP, HOSTED = "aio/own_loop.h", "aio/hosted.h"
BUNDLE = "core/bundle.h"
UNICODE = "objects/unicode.h"
CODECS, CODED = "objects/codecs.h", "objects/coded_text.h"
TEMPLATES = ("objects/list.h", "objects/set.h", "objects/sort.h")
SECTION = "//// "


@dataclass(frozen=True)
class CProgram:
    text: str
    link: tuple[str, ...] = ()
    written: frozenset[str] = frozenset()
    changing: tuple[str, ...] = ()


@cache
def header(name: str) -> str:
    return files("typethon").joinpath("runtime", name).read_text()


class Included:
    def __init__(self, number: ErrorNumber) -> None:
        self.number = number
        self.placed: dict[str, Header] = {}

    def texts(self, parts: Iterable[Part]) -> list[str]:
        return [text for part in parts for text in self.texts_of(part)]

    def texts_of(self, part: Part) -> list[str]:
        if isinstance(part, str):
            return [part]
        if part.file in self.placed:
            return []
        self.placed[part.file] = part
        return [*part.before(self.number), header(part.file)]

    def unicode(self) -> set[str]:
        return {use for part in self.placed.values() for use in part.unicode}

    def link(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(flag for part in self.placed.values() for flag in part.link))


@cache
def sections(name: str) -> dict[str, Template]:
    parts = (part.partition("\n") for part in header(name).split(SECTION)[1:])
    return {title: Template(body) for title, _, body in parts}


def instantiate(name: str, section: str, values: Mapping[str, str]) -> list[str]:
    lines = [line for line in sections(name)[section].substitute(values).splitlines() if line.strip()]
    starts = [i for i, line in enumerate(lines) if line.startswith("static ")]
    return ["\n".join(lines[a:b]) for a, b in zip(starts, [*starts[1:], len(lines)], strict=True)]
