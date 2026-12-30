import re
import subprocess
from pathlib import Path

import pytest
from support.native import origin_of, run_cpython

from typethon import driver, objects
from typethon.codegen.headers import CProgram
from typethon.diagnostics.errors import InternalError
from typethon.units import parts_of, reached_parts, units_of, with_constants

RUN = Path(__file__).parents[1] / "run"
PROGRAMS = [
    "functions/async_tasks.py",
    "models/dump_after_errors.py",
    "modules/http_server_error_format.py",
    "modules/library_ipaddress.py",
    "modules/configparser_plain.py",
    "programs/argparse_type_by_command.py",
]
RUNTIME = Path(driver.__file__).parent / "runtime"
FLAGS = ["-std=c11", "-O0", "-fwrapv"]
MACRO = re.compile(r"#define(?:.*\\\n)*.*")
GUARD = '\n\nif __name__ == "__main__":\n    main()\n'
WORDS = """def count(words: list[str]) -> dict[str, int]:
    seen: dict[str, int] = {}
    for word in words:
        seen[word] = seen.get(word, 0) + 1
    return seen


def main() -> None:
    print(count("a b a c b a".split()))
"""


def c_of(path: Path) -> CProgram:
    return driver.to_c(path.read_text(), origin_of(path))


@pytest.mark.parametrize("name", PROGRAMS)
def test_a_program_compiled_in_units_prints_what_cpython_prints(name: str, tmp_path: Path) -> None:
    source, exe = RUN / name, tmp_path / "prog"
    driver.compile_units(c_of(source), tmp_path / "prog.c", FLAGS, exe)
    assert subprocess.check_output([exe], text=True, timeout=60) == run_cpython(source.read_text()).stdout


@pytest.mark.parametrize("name", PROGRAMS)
def test_each_definition_of_the_c_is_found(name: str) -> None:
    unnamed = [part.text for part in parts_of(c_of(RUN / name).text) if not part.name]
    assert [text for text in unnamed if re.search(r"\bstatic ", MACRO.sub("", text))] == []


@pytest.mark.parametrize(
    "line",
    [
        "static int64_t tt_a, tt_b;",
        "static void (*tt_a)(void), (*tt_b)(void);",
        "static void tt_a(void), tt_b(void);",
        "static int64_t tt_a; static int64_t tt_b(void) { return tt_a; }",
        "static const char *const tt_a[] = {NULL}; static bool tt_b(void) { return true; }",
    ],
)
def test_two_definitions_on_one_line_are_refused(line: str) -> None:
    with pytest.raises(InternalError):
        parts_of(line)


@pytest.mark.parametrize("path", sorted(RUNTIME.rglob("*.h")), ids=lambda path: path.name)
def test_each_line_of_the_runtime_defines_one_thing(path: Path) -> None:
    assert parts_of(path.read_text())


def test_a_change_of_the_program_leaves_the_unit_of_the_libraries_as_it_was() -> None:
    before = driver.to_c(WORDS + GUARD)
    after = driver.to_c(WORDS.replace("print(count(", 'print("counted")\n    print(count(') + GUARD)
    old, new = units_of(before), units_of(after)
    assert old["library0"] == new["library0"]
    assert old["program0"] != new["program0"]


def test_a_variable_that_no_reached_function_changes_is_a_constant() -> None:
    values, setter = "static int tt_a;\nstatic int tt_b;\n", "static void tt_set(void) { tt_a = 1; }\n"
    code = f"{values}{setter}int main(void) {{ tt_b++; return tt_a; }}"
    given = {part.name: part.text for part in with_constants(reached_parts(parts_of(code)))}
    assert (given["tt_a"], given["tt_b"]) == ("static int const tt_a;", "static int tt_b;")
    assert "tt_set" not in given


def test_a_variable_that_a_macro_is_given_is_no_constant() -> None:
    code = "static PyObject *tt_a;\nint main(void) { Py_CLEAR(tt_a); return 0; }"
    assert "static PyObject *tt_a;" in [part.text for part in with_constants(reached_parts(parts_of(code)))]


def test_a_variable_stands_in_one_unit() -> None:
    code = c_of(RUN / PROGRAMS[0])
    units = units_of(code).values()
    values = [part for part in parts_of(code.text) if part.kind == "value"]
    assert values
    for part in values:
        assert sum(part.text in text or part.shared in text.split("\n") for text in units) <= 1, part.name


def test_a_second_build_compiles_only_what_changed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    compiled: list[str] = []
    run = driver.run_compiler

    def counted(command: list[str], c_path: Path, text: str | None = None) -> None:
        compiled.append("unit" if text else "link")
        run(command, c_path, text)

    monkeypatch.setattr(driver, "run_compiler", counted)
    driver.build(WORDS + GUARD, tmp_path / "prog")
    first = compiled.count("unit")
    compiled.clear()
    driver.build(WORDS + GUARD, tmp_path / "prog")
    assert (first > 1, compiled) == (True, ["link"])
    driver.build(WORDS.replace("a b a", "b b a") + GUARD, tmp_path / "prog")
    assert 0 < compiled.count("unit") < first
    assert subprocess.check_output([tmp_path / "prog"], text=True) == "{'b': 3, 'a': 2, 'c': 1}\n"


def test_objects_not_used_for_long_are_deleted(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(objects, "MOST_BYTES", 25)
    monkeypatch.setattr(objects, "IN_USE", 0.0)
    for i in range(4):
        (tmp_path / f"{i}.o").write_bytes(b"0123456789")
        objects.os.utime(tmp_path / f"{i}.o", (i, i))
    objects.trim(tmp_path)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["2.o", "3.o"]


def test_a_cache_that_cannot_be_written_is_not_needed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "cache").write_text("a file")
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    driver.build(WORDS + GUARD, tmp_path / "prog")
    assert subprocess.check_output([tmp_path / "prog"], text=True) == "{'a': 3, 'b': 2, 'c': 1}\n"
