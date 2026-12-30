import ast
import io
import re
import tokenize
from pathlib import Path

import pytest

from typethon import driver
from typethon.middle.library import DEFINITIONS_FILE

ROOT = Path(__file__).parents[2]
PACKAGE = ROOT / "src" / "typethon"
TOOL_COMMENT = re.compile(r"#\s*(noqa|type:\s*ignore)\b")
ALLOCATION = re.compile(r"\btt_(str_)?(?:re)?alloc\(")
PARAMETER = re.compile(r"(size_t|int64_t) \w+")
RUNTIME = PACKAGE / "runtime"
HEADER_PATHS = sorted(RUNTIME.rglob("*.h"))
C_SOURCES = [
    *HEADER_PATHS,
    *(PACKAGE / "codegen" / name for name in ("unicode.py", "emit_program.py", "extension.py", "structs.py")),
    *(PACKAGE / "codegen" / name for name in ("python_values.py", "special_slots.py", "raised_classes.py")),
    *(PACKAGE / "codegen" / name for name in ("classes.py", "lists.py", "optionals.py", "tuples.py", "unions.py")),
    *(PACKAGE / "codegen" / name for name in ("comparisons.py", "folds.py", "keys.py", "sorting.py", "shown.py")),
    *(PACKAGE / "codegen" / name for name in ("text_parts.py", "values.py")),
]
MAX_LINES = 1000
TEST_FOLDERS = {"compiler", "output", "server", "suites", "repo"}
HELPER_FOLDERS = {"limits", "support", "fuzz"}
CASE_FOLDERS = {"new", "run", "ui", "web", "packages"}
DEFINITIONS = ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef
REPO_PATH = re.compile(r"`((?:tests|bench|docs|scripts|examples|src/typethon)/[\w./-]*[\w/])`")
DOCS = sorted(
    [
        ROOT / "README.md",
        ROOT / "CLAUDE.md",
        *(ROOT / "docs").rglob("*.md"),
        *(PACKAGE / "diagnostics" / "explain").glob("*.md"),
    ]
)


MODULES = sorted(p for p in PACKAGE.rglob("*.py") if p.name not in ("__init__.py", DEFINITIONS_FILE))


def suite_sources() -> list[Path]:
    folders = sorted(TEST_FOLDERS | HELPER_FOLDERS)
    return [ROOT / "tests" / "conftest.py", *(p for f in folders for p in (ROOT / "tests" / f).glob("*.py"))]


def compiler_sources() -> list[Path]:
    return sorted([*PACKAGE.rglob("*.py"), *suite_sources(), *(ROOT / "bench").glob("*.py")])


def files_in(folder: Path) -> list[Path]:
    return sorted(p for p in folder.iterdir() if p.name != "__pycache__")


def test_every_folder_of_modules_is_a_package() -> None:
    assert sorted(str(p) for p in {m.parent for m in MODULES} if not (p / "__init__.py").exists()) == []


def test_package_holds_only_modules_and_the_runtime() -> None:
    held = [("runtime", ".h"), ("diagnostics/explain", ".md")]
    assert {name: outsiders(PACKAGE / name, (suffix,)) for name, suffix in held} == {name: [] for name, _ in held}
    known = tuple(PACKAGE / name for name, _ in held)
    files = [p for p in PACKAGE.rglob("*") if p.is_file() and not any(p.is_relative_to(k) for k in known)]
    assert [str(p) for p in files if p.suffix != ".py" and "__pycache__" not in p.parts] == []


def test_every_runtime_header_is_emitted() -> None:
    nodes = [node for path in MODULES for node in ast.walk(ast.parse(path.read_text()))]
    texts = {node.value for node in nodes if isinstance(node, ast.Constant)}
    assert [str(path) for path in HEADER_PATHS if str(path.relative_to(RUNTIME)) not in texts] == []


PROJECTS = "projects"


def area_folders(kind: str) -> list[Path]:
    folder = ROOT / "tests" / kind
    assert [p.name for p in files_in(folder) if not p.is_dir()] == []
    return [p for p in files_in(folder) if p.name != PROJECTS]


def project_folders(kind: str) -> list[Path]:
    return files_in(ROOT / "tests" / kind / PROJECTS)


@pytest.mark.parametrize("folder", area_folders("ui"), ids=lambda p: p.name)
def test_rejected_programs_come_with_their_error(folder: Path) -> None:
    stems = {p.name.split(".")[0] for p in files_in(folder)}
    pairs = [p.name for p in files_in(folder) if p.suffix not in (".py", ".err", ".fixed")]
    pairs += [p.name for p in folder.glob("*.fixed") if not p.with_suffix(".py").exists()]
    unpaired = [s for s in stems if not ((folder / f"{s}.py").exists() and (folder / f"{s}.err").exists())]
    pairs += [f"{s}.py or {s}.err" for s in unpaired]
    assert pairs == []


@pytest.mark.parametrize("folder", area_folders("run"), ids=lambda p: p.name)
def test_run_programs_hold_only_sources_and_expected_output(folder: Path) -> None:
    wrong = [p.name for p in files_in(folder) if p.suffix not in (".py", ".out")]
    wrong += [p.name for p in folder.glob("*.out") if not p.with_suffix(".py").exists()]
    assert wrong == []


def outsiders(folder: Path, suffixes: tuple[str, ...]) -> list[str]:
    files = [p for p in folder.rglob("*") if p.is_file() and "__pycache__" not in p.parts]
    return [str(p.relative_to(folder)) for p in files if p.suffix not in suffixes]


@pytest.mark.parametrize("kind", ["run", "ui"])
def test_projects_hold_a_main_and_the_files_it_imports(kind: str) -> None:
    wanted = {"run": ("main.py",), "ui": ("main.py", "main.err")}[kind]
    for folder in project_folders(kind):
        missing = [name for name in wanted if not (folder / name).is_file()]
        assert (folder.name, missing, outsiders(folder, (".py", ".err", ".env", ".txt", ".csv"))) == (
            folder.name,
            [],
            [],
        )


def test_test_folder_holds_only_tests_and_helpers() -> None:
    names = {p.name for p in files_in(ROOT / "tests")}
    assert names == {"conftest.py"} | TEST_FOLDERS | HELPER_FOLDERS | CASE_FOLDERS
    tests = [p for f in TEST_FOLDERS for p in files_in(ROOT / "tests" / f)]
    assert [str(p) for p in tests if not p.match("test_*.py")] == []


NAMED_TUPLE_METHODS = ("_replace", "_asdict")


@pytest.mark.parametrize("path", compiler_sources(), ids=lambda p: str(p.relative_to(ROOT)))
def test_no_underscore_definitions(path: Path) -> None:
    tree = ast.parse(path.read_text())
    names = [
        node.name
        for node in ast.walk(tree)
        if isinstance(node, DEFINITIONS)
        and node.name.startswith("_")
        and not (node.name.startswith("__") and node.name.endswith("__"))
        and not (path.name == "definitions.py" and node.name in NAMED_TUPLE_METHODS)
    ]
    assert names == []


@pytest.mark.parametrize("path", compiler_sources(), ids=lambda p: str(p.relative_to(ROOT)))
def test_no_comments_or_docstrings(path: Path) -> None:
    source = path.read_text()
    tokens = tokenize.generate_tokens(io.StringIO(source).readline)
    comments = [t.string for t in tokens if t.type == tokenize.COMMENT and not TOOL_COMMENT.search(t.string)]
    tree = ast.parse(source)
    owners = [tree, *(n for n in ast.walk(tree) if isinstance(n, DEFINITIONS))]
    docstrings = [getattr(n, "name", path.name) for n in owners if ast.get_docstring(n, clean=False) is not None]
    assert (comments, docstrings) == ([], [])


@pytest.mark.parametrize("path", sorted({*MODULES} - {PACKAGE / "syntax" / "astutil.py"}), ids=str)
def test_a_node_the_compiler_writes_keeps_the_code_it_stands_for(path: Path) -> None:
    used = {n.attr for n in ast.walk(ast.parse(path.read_text())) if isinstance(n, ast.Attribute)}
    assert used & {"unparse", "copy_location"} == set()


@pytest.mark.parametrize("path", [*compiler_sources(), *HEADER_PATHS], ids=lambda p: str(p.relative_to(ROOT)))
def test_files_stay_under_the_line_limit(path: Path) -> None:
    assert len(path.read_text().splitlines()) <= MAX_LINES


def test_no_class_declares_a_method_another_class_writes() -> None:
    stubs = [
        f"{path.stem}.{owner.name}.{node.name}"
        for path in MODULES
        for owner in ast.walk(ast.parse(path.read_text()))
        if isinstance(owner, ast.ClassDef)
        for node in owner.body
        if isinstance(node, ast.FunctionDef) and [ast.unparse(s) for s in node.body] == ["raise NotImplementedError"]
    ]
    assert stubs == []


def classes_of(package: str) -> list[ast.ClassDef]:
    trees = [ast.parse(path.read_text()) for path in MODULES if path.parent.name == package]
    return [node for tree in trees for node in ast.walk(tree) if isinstance(node, ast.ClassDef)]


def is_dataclass(node: ast.ClassDef) -> bool:
    return any(ast.unparse(d).startswith("dataclass") for d in node.decorator_list)


@pytest.mark.parametrize("package", ["typeck", "mir"])
def test_checker_and_mir_are_functions_over_data(package: str) -> None:
    classes = classes_of(package)
    decorators = [(c.name, ast.unparse(d)) for c in classes for f in c.body for d in getattr(f, "decorator_list", [])]
    assert [name for name, text in decorators if text.endswith("abstractmethod")] == []
    plain = {c.name for c in classes if not is_dataclass(c)}
    bases = [(c.name, ast.unparse(base).partition("[")[0]) for c in classes for base in c.bases]
    assert classes
    assert [(name, base) for name, base in bases if base in plain or base == "ABC"] == []


@pytest.mark.parametrize("doc", DOCS, ids=lambda p: str(p.relative_to(ROOT)))
def test_paths_named_in_docs_exist(doc: Path) -> None:
    named = {m for m in REPO_PATH.findall(doc.read_text()) if not re.search(r"[A-Z]{2,}", m)}
    assert sorted(m for m in named if not (ROOT / m).exists()) == []


def test_every_doc_is_linked_from_the_readme() -> None:
    readme = (ROOT / "README.md").read_text()
    docs = [str(p.relative_to(ROOT)) for p in (ROOT / "docs").rglob("*.md")]
    assert sorted(d for d in docs if f"]({d})" not in readme) == []


def test_every_module_has_one_row_in_the_stage_table() -> None:
    text = (ROOT / "docs" / "internals" / "architecture.md").read_text()
    assert [m for m in (str(p.relative_to(PACKAGE)) for p in MODULES) if text.count(f"| `{m}` |") != 1] == []


def call_arguments(text: str, start: int) -> str:
    depth, at = 1, start
    while depth:
        depth += {"(": 1, ")": -1}.get(text[at], 0)
        at += 1
    return text[start : at - 1]


def without_checked_sizes(argument: str) -> str:
    while (at := argument.find("tt_size(")) >= 0:
        inner = call_arguments(argument, at + len("tt_size("))
        argument = argument[:at] + argument[at + len("tt_size(") + len(inner) + 1 :]
    return argument


@pytest.mark.parametrize("path", C_SOURCES, ids=lambda p: p.name)
def test_allocation_sizes_use_checked_arithmetic(path: Path) -> None:
    text = path.read_text()
    sizes = [
        without_checked_sizes(call_arguments(text, m.end())).split(",")[0 if m.group(1) else -1]
        for m in ALLOCATION.finditer(text)
    ]
    assert [size for size in sizes if re.search(r"[+*]|-(?!>)", size) and not PARAMETER.fullmatch(size.strip())] == []


def unsequenced(text: str) -> list[str]:
    text = re.sub(r'"(\\.|[^"\\])*"', '""', re.sub(r"'(\\.|[^'\\])'", "0", text))
    found = []
    for call in re.finditer(r"\b\w+\(", text):
        args = call_arguments(text, call.end())
        for inner in re.finditer(r"\b\w+\(", args):
            nested = call_arguments(args, inner.end())
            outside = args[: inner.start()] + args[inner.end() + len(nested) + 1 :]
            found += [
                f"{call.group()}{args})"
                for name in re.findall(r"(?<!&)&(\w+)\b(?![.\[]|->)", nested)
                if re.search(rf"(?<![\w.>&]){name}\b", outside)
            ]
    return found


@pytest.mark.parametrize("path", HEADER_PATHS, ids=lambda p: p.name)
def test_no_argument_reads_a_variable_another_argument_writes(path: Path) -> None:
    assert unsequenced(path.read_text()) == []


FAILING_STRS = """
def first(d: dict[str, str], k: str) -> str:
    if k == "":
        raise ValueError(k)
    return d[k]


def main() -> None:
    print(first({"a": "b"}, "a"), chr(65), f"{len('a') + 1114111:>4c}", "ab"[1])
"""


@pytest.mark.parametrize("path", HEADER_PATHS, ids=lambda p: p.name)
def test_no_failed_str_holds_a_null_pointer(path: Path) -> None:
    assert "return (tt_str){0}" not in path.read_text()


def test_no_generated_str_holds_a_null_pointer() -> None:
    program = driver.to_c(FAILING_STRS + '\n\nif __name__ == "__main__":\n    main()\n')
    assert "return (tt_str){0}" not in program.text


LOCALE_CLASS = re.compile(r"\bis(?:alnum|alpha|digit|lower|space|upper|xdigit)\b|\bto(?:lower|upper)\b|ctype\.h")


@pytest.mark.parametrize("path", HEADER_PATHS, ids=lambda p: p.name)
def test_no_runtime_header_reads_a_character_class_of_the_locale(path: Path) -> None:
    assert LOCALE_CLASS.findall(path.read_text()) == []


BARE_READS = re.compile(
    r"\b(?:PyList_(?:GET_ITEM|GET_SIZE|GetItem\w*)|PyDict_Next|PySequence_Fast\w*|PySetObject|setentry|PySet_MINSIZE)\b"
)
READERS = {RUNTIME / "core" / "python_walk.h", RUNTIME / "core" / "python_sets.h"}


def test_a_python_container_is_read_through_the_walk_alone() -> None:
    paths = [path for path in (*HEADER_PATHS, *PACKAGE.rglob("*.py")) if path not in READERS]
    assert [path.name for path in paths if BARE_READS.search(path.read_text())] == []
