import ast
import re
from collections.abc import Iterator
from pathlib import Path

from typethon.libraries.registry import LIBRARIES
from typethon.middle.library import Library

PACKAGE = Path(__file__).parents[2] / "src" / "typethon"
FOLDERS = PACKAGE / "libraries"
CORE = (
    *("typeck", "stdlib", "codegen", "lowering", "mir", "resolve"),
    *("expand", "validate", "middle", "syntax", "diagnostics"),
)
C_PREFIX = re.compile(r"\btt_[a-z0-9]+_")
ALSO_A_WORD_OF_THE_LANGUAGE_OR_OF_A_MESSAGE = {"contextlib", "dataclasses", "random", "string", "sys"}
PREFIX_THE_EVENT_LOOP_ALSO_DEFINES = {"tt_limit_"}


def named_by(library: Library) -> Iterator[str]:
    yield from (library.name, *library.names, *library.sources, *library.rewritten, *library.packages)
    yield from (*(t.name for t in library.types), *(d.qualified for d in library.distinct))
    yield from (*library.class_rules, *library.hidden, *library.generics, *library.fills, *library.runs_first)
    yield from (library.errors.bases if library.errors is not None else ())
    yield from (library.runner, *library.main_calls, *(library.wrapper_mark or ()))
    yield from (path for path in (*library.functions, *library.derived, *library.constants) if "." in path)
    yield from (*library.headers, *(need.header for need in library.needs))
    yield from (header for found in library.natives.values() for native in found for header in native.includes)


def library_words() -> set[str]:
    folders = {p.name for p in FOLDERS.iterdir() if p.is_dir() and p.name != "__pycache__"}
    named = {word for library in LIBRARIES.known for word in named_by(library)}
    return (folders | named) - ALSO_A_WORD_OF_THE_LANGUAGE_OR_OF_A_MESSAGE - {""}


def c_prefixes() -> set[str]:
    called = [native.c for found in LIBRARIES.natives.values() for native in found]
    return {prefix for c in called for prefix in C_PREFIX.findall(c)} - PREFIX_THE_EVENT_LOOP_ALSO_DEFINES


def core_nodes() -> Iterator[tuple[str, ast.AST]]:
    for path in sorted(p for name in CORE for p in (PACKAGE / name).rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text())):
            yield f"{path.relative_to(PACKAGE)}:{getattr(node, 'lineno', 0)}", node


def imported(node: ast.AST) -> list[str]:
    if isinstance(node, ast.ImportFrom):
        return [f"{node.module}.{a.name}" for a in node.names]
    return [a.name for a in node.names] if isinstance(node, ast.Import) else []


def test_no_core_package_names_a_library() -> None:
    words, prefixes = library_words(), c_prefixes()
    found = [
        f"{place} names `{node.value}`"
        for place, node in core_nodes()
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and (node.value in words or not prefixes.isdisjoint(C_PREFIX.findall(node.value)))
    ]
    assert found == []


def test_no_core_package_imports_a_library() -> None:
    found = [
        f"{place} imports `{name}`"
        for place, node in core_nodes()
        for name in imported(node)
        if f"{name}.".startswith("typethon.libraries.")
    ]
    assert found == []
