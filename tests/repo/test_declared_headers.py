import ast
import functools
import re
from collections import Counter
from collections.abc import Iterable, Iterator
from pathlib import Path

from support.c_calls import functions
from support.runtime_c import WORD, defining_files, runtime_texts

from typethon.codegen.headers import (
    ASYNC,
    BUNDLE,
    CODECS,
    CODED,
    EXTENSION,
    HOSTED,
    OWN_LOOP,
    RUNTIME,
    SHELLS,
    TEMPLATES,
    UNICODE,
)
from typethon.libraries.registry import LIBRARIES
from typethon.middle.types import JSONV, ClassT

ROOT = Path(__file__).parents[2]
SOURCE = ROOT / "src" / "typethon"
FOLDERS = ("codegen", "libraries")
WRITERS = [SOURCE / "driver.py", *(path for name in FOLDERS for path in sorted((SOURCE / name).rglob("*.py")))]
MODULES = [path for path in WRITERS if path.name != "definitions.py"]
C_NAME = re.compile(r"\b(?:tt|TT)_|#include")
TEXT_SEARCHES = ("startswith", "endswith", "find", "rfind", "index", "rindex", "count", "partition", "split")
PATTERN_SEARCHES = ("search", "match", "fullmatch", "findall", "finditer")
CALLED = "called"
CODEGEN = {"driver.py", "codegen"}
PATTERNS_IN_CODEGEN = {
    ("codegen/c_definitions.py", "IDENTIFIER.findall"): 1,
    ("codegen/unicode.py", "re.findall"): 1,
    ("codegen/unicode.py", "re.finditer"): 1,
}


@functools.cache
def tree_of(path: Path) -> ast.Module:
    return ast.parse(path.read_text())


@functools.cache
def places() -> dict[str, set[str]]:
    return defining_files()


def holds_c_name(node: ast.AST) -> bool:
    texts = (n.value for n in ast.walk(node) if isinstance(n, ast.Constant) and isinstance(n.value, str))
    return any(C_NAME.search(text) for text in texts)


def names_in(node: ast.AST, use: type[ast.expr_context]) -> list[str]:
    return [n.id for n in ast.walk(node) if isinstance(n, ast.Name) and isinstance(n.ctx, use)]


def named_values(tree: ast.AST) -> Iterator[tuple[str, ast.expr]]:
    for node in ast.walk(tree):
        match node:
            case (
                ast.Assign(targets=[target], value=value)
                | ast.AnnAssign(target=target, value=ast.expr() as value)
                | ast.comprehension(target=target, iter=value)
                | ast.For(target=target, iter=value)
            ):
                yield from ((name, value) for name in names_in(target, ast.Store))


@functools.cache
def constants(path: Path) -> dict[str, ast.expr]:
    return {name: value for node in tree_of(path).body for name, value in named_values(node) if name.isupper()}


def seen_constants(path: Path) -> dict[str, ast.expr]:
    seen = dict(constants(path))
    for node in tree_of(path).body:
        if isinstance(node, ast.ImportFrom) and node.module is not None:
            file = SOURCE.parent / f"{node.module.replace('.', '/')}.py"
            given = constants(file) if file in MODULES else {}
            seen |= {alias.asname or alias.name: given[alias.name] for alias in node.names if alias.name in given}
    return seen


def sought(node: ast.AST) -> list[ast.expr]:
    match node:
        case ast.Compare(left=left, ops=[ast.In() | ast.NotIn()], comparators=[held]):
            return [] if isinstance(held, ast.Attribute) and held.attr == CALLED else [left]
        case ast.Call(func=ast.Attribute(attr=name), args=args) if name in TEXT_SEARCHES:
            return args
        case ast.Call(func=ast.Attribute(value=pattern, attr=name), args=args) if name in PATTERN_SEARCHES:
            return [pattern, *args[:1]]
    return []


def looks_for_c(needle: ast.expr, values: dict[str, ast.expr]) -> bool:
    named = [values[name] for name in names_in(needle, ast.Load) if name in values]
    tables = [values[name] for value in named for name in names_in(value, ast.Load) if name in values]
    return any(map(holds_c_name, [needle, *named, *tables]))


def parts(tree: ast.Module) -> list[ast.stmt]:
    return [part for node in tree.body for part in (node.body if isinstance(node, ast.ClassDef) else [node])]


def c_searches(path: Path) -> Iterator[str]:
    known = seen_constants(path)
    for part in parts(tree_of(path)):
        values = known | dict(named_values(part))
        for node in ast.walk(part):
            if any(looks_for_c(needle, values) for needle in sought(node)):
                yield f"{path.relative_to(ROOT)}: {ast.unparse(node)}"


def test_nothing_is_decided_by_a_c_name_in_a_text() -> None:
    assert [found for path in MODULES for found in c_searches(path)] == []


def test_the_only_pattern_run_over_generated_c_drops_helpers_nothing_calls() -> None:
    calls = [
        (str(path.relative_to(SOURCE)), ast.unparse(node.func))
        for path in MODULES
        if path.relative_to(SOURCE).parts[0] in CODEGEN
        for node in ast.walk(tree_of(path))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in PATTERN_SEARCHES
    ]
    assert Counter(calls) == PATTERNS_IN_CODEGEN


def named_files() -> set[str]:
    natives = {file for files in LIBRARIES.includes.values() for file in files}
    types = {file for files in LIBRARIES.type_headers.values() for file in files}
    return natives | types | {need for header in LIBRARIES.headers.values() for need in header.needs}


def test_every_header_a_library_names_is_listed_once() -> None:
    listed = Counter(header.file for library in LIBRARIES.known for header in library.headers)
    assert [file for file, times in listed.items() if times > 1] == []
    assert sorted(named_files() - set(listed)) == []


def held_classes() -> list[ClassT]:
    return [ClassT(name, rules) for library in LIBRARIES.known for name, rules in library.class_rules.items()]


def test_every_header_is_the_core_s_or_one_library_s() -> None:
    core = {*RUNTIME, *ASYNC, OWN_LOOP, HOSTED, *EXTENSION, BUNDLE, SHELLS, UNICODE, CODECS, CODED, *TEMPLATES}
    crossing = {
        twin.header
        for t in (JSONV, *(t for library in LIBRARIES.known for t in library.types), *held_classes())
        if (twin := t.rules.twin) is not None and twin.header
    }
    held = {str(path.relative_to(SOURCE / "runtime")) for path in (SOURCE / "runtime").rglob("*.h")}
    assert sorted(core & set(LIBRARIES.headers)) == []
    assert sorted(held ^ (core | crossing | set(LIBRARIES.headers))) == []


def lacking(words: Iterable[str], files: Iterable[str]) -> list[str]:
    placed = LIBRARIES.with_needs(files)
    waits = any(LIBRARIES.headers[file].on_loop for file in placed)
    held = {*RUNTIME, *EXTENSION, UNICODE, *TEMPLATES, *((*ASYNC, OWN_LOOP) if waits else ()), *placed}
    return sorted(word for word in set(words) if held.isdisjoint(places().get(word, held)))


def test_every_header_lists_the_headers_whose_names_it_uses() -> None:
    texts = runtime_texts()
    found = {file: lacking(WORD.findall(texts[file]), [file]) for file in LIBRARIES.headers}
    assert {file: words for file, words in found.items() if words} == {}


def test_a_function_of_the_runtime_has_a_name_of_its_own() -> None:
    folder = SOURCE / "runtime"
    for other in (OWN_LOOP, HOSTED):
        paths = [path for path in folder.rglob("*.h") if path != folder / other]
        names = Counter(name for path in paths for name in functions(path.read_text()))
        assert [name for name, count in names.items() if count > 1] == [], "a program may include both headers"


def test_every_native_names_the_header_that_defines_it() -> None:
    assert [c for c, files in LIBRARIES.includes.items() if lacking([c], files)] == []
