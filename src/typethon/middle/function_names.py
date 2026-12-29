import ast
from dataclasses import dataclass

ASYNC_SOURCE = "$ai"
UNFINISHED = "$unfinished"
INIT = "__module_values__"
UNKNOWN = "$unknown"
LOCALS = ".<locals>."
LAMBDA = "<lambda>"
MODULE = "<module>"
WRITTEN_IN = "written_in"
WRITTEN_AS = "written_as"
MEANT = "meant"
WRAPPER = "wrapper"
MADE_FROM = "made_from"


@dataclass(frozen=True)
class Wrapper:
    name: str
    path: str
    doc: str | None
    at: tuple[tuple[int | None, int, int], ...]
    wraps: bool


def nested(parent: str, name: str) -> str:
    return parent + LOCALS + name


def starts(name: str) -> bool:
    return name.startswith(INIT)


def shown_name(name: str) -> str:
    last = name.rpartition(LOCALS)[2] or name
    return last[:1] + last[1:].partition("$")[0]


def stands_in(name: str) -> bool:
    return shown_name(name) == LAMBDA and "_" in name.rpartition(LOCALS)[2]


FIELD_LOCAL = "self."
KEY_LOCAL = "$k"
PART_LOCAL = "$n"
SWAP_LOCAL = "$s"
MATCH_SUBJECT = "$ms"


def field_local(name: str) -> str:
    return FIELD_LOCAL + name


SUPER = "$"
CLASS_METHOD = "class_method"


def inherited(name: str, base: str) -> str:
    return f"{name}{SUPER}{base}"


PYTHON = "python"


def for_python(name: str) -> bool:
    return name.endswith(SUPER + PYTHON)


def python_method(name: str) -> str:
    return name.rpartition(".")[2].removesuffix(SUPER + PYTHON)


def given_name(name: str) -> str:
    return f"{name}{SUPER}given"


def public(name: str) -> bool:
    method = name.rpartition(".")[2]
    plain = LOCALS not in name and "(" not in name and "[" not in name and not name.startswith("$")
    return plain and not method.startswith("_") and SUPER not in method


def written_path(name: str, node: ast.stmt) -> str:
    owner, _, last = name.rpartition(".")
    if for_python(name):
        return f"{owner}.{python_method(name)}"
    if not owner or node.lineno < 1:
        return name
    marks = vars(node)
    return f"{marks.get(WRITTEN_IN, owner)}.{marks.get(WRITTEN_AS, last)}"
