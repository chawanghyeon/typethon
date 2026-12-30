import re
import subprocess
from collections import Counter
from contextlib import suppress
from pathlib import Path

import pytest
from support import cache, grouped
from support.native import GUARD, PROGRAMS, ROOT, generated_c, program_c
from support.reached import reached

from typethon import driver
from typethon.codegen import emit_func
from typethon.codegen.headers import EXTENSION, header
from typethon.diagnostics.errors import CompileError
from typethon.libraries.registry import LIBRARIES
from typethon.middle.intrinsic import Intrinsic
from typethon.typeck.callee import LOOP_BUILTINS
from typethon.typeck.methods import METHOD_OWNERS
from typethon.typeck.number_methods import FLOAT_METHODS, INT_METHODS
from typethon.validate.builtin_names import BUILTINS

INITIALIZED = re.compile(r"^    \S.* _\d+ = (NULL|\{0\});$", re.MULTILINE)


def test_temporaries_are_declared_without_initializers() -> None:
    lines = "".join(f'    print({i}, f"[{{{i}:>5}}]")\n' for i in range(20))
    code = driver.to_c("def main() -> None:\n" + lines + GUARD).text
    assert INITIALIZED.findall(code) == []


WARNINGS = [
    f"-Werror={name}"
    for name in ("uninitialized", "sometimes-uninitialized", "conditional-uninitialized", "shorten-64-to-32")
]


UNASSIGNED = ["clang", "-std=c11", "-fsyntax-only", *WARNINGS]


def warned(code: str, c_path: Path) -> str:
    def run() -> str:
        c_path.write_text(code)
        return subprocess.run([*UNASSIGNED, str(c_path)], check=False, capture_output=True, text=True).stderr

    return cache.observed("unassigned", (cache.c_compiler("clang"), UNASSIGNED, code), run)


def clean_beside(path: Path, c_path: Path) -> list[str]:
    beside = grouped.neighbours(path, PROGRAMS)

    def clean() -> list[str]:
        codes: dict[str, str] = {}
        for other in beside:
            with suppress(CompileError):
                codes[other.stem] = program_c(other.read_text()).text
        return [] if warned(grouped.joined_c([*codes.values()], "main")[0], c_path) else [*codes]

    sources = [other.read_text() for other in beside]
    return cache.computed("clean", (cache.compiler(), cache.c_compiler("clang"), UNASSIGNED, sources), clean)


@pytest.mark.parametrize("path", PROGRAMS, ids=lambda p: p.stem)
def test_no_local_is_read_before_it_is_assigned(path: Path, tmp_path: Path) -> None:
    c_path = tmp_path / "prog.c"
    assert path.stem in clean_beside(path, c_path) or warned(program_c(path.read_text()).text, c_path) == ""


def test_the_functions_a_program_reaches_are_all_it_needs_to_compile(tmp_path: Path) -> None:
    c_path = tmp_path / "prog.c"
    for name in ("numbers/int_float_methods", "models/json_schema_bytes", "functions/async_streams"):
        code = program_c((ROOT / "tests" / "run" / f"{name}.py").read_text()).text
        c_path.write_text(reached(code))
        subprocess.run(["clang", "-std=c11", "-fsyntax-only", "-Wno-everything", str(c_path)], check=True)
        assert reached(reached(code)) == reached(code) != code


def test_only_a_change_the_program_reaches_changes_what_it_reaches() -> None:
    code = "static int a(void) {\n    return 1;\n}\nstatic int b(void);\nstatic int c(void) { return 2; }\n"
    code += "static int b(void)\n{\n    return c();\n}\nint main(void) {\n    return b();\n}\n"
    assert reached(code) == reached(code.replace("return 1", "return 3"))
    assert reached(code) != reached(code.replace("return 2", "return 3"))


STDIO_OUTPUT = re.compile(r"\b(putchar|fputs|printf)\(|\bfwrite\((?![^;]*, (?:stderr|f->fp)\))|\bstdout\b")
C_LITERAL = re.compile(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'')


@pytest.mark.parametrize("path", PROGRAMS, ids=lambda p: p.stem)
def test_output_goes_through_the_runtime_buffer(path: Path) -> None:
    code = generated_c(path)
    assert STDIO_OUTPUT.findall(C_LITERAL.sub("''", code)) == []


def test_a_literal_is_filled_by_one_loop() -> None:
    items = ", ".join(str(i) for i in range(100))
    words = ", ".join(repr(f"w{i}") for i in range(100))
    pairs = ", ".join(f"{i}: {i}" for i in range(100))
    lines = [f"xs = [{items}]", f"ws = [{words}]", f"d = {{{pairs}}}", "print(len(xs), len(ws), len(d))"]
    code = driver.to_c("def main() -> None:\n" + "".join(f"    {line}\n" for line in lines) + GUARD).text
    body = code[code.index("tt_fn_main(void) {") :]
    assert (body.count("tt_push_"), body.count('tt_str_new("w'), body.count("tt_put_")) == (0, 0, 1)


def test_every_intrinsic_has_one_rendering() -> None:
    assert Counter([*emit_func.INTRINSICS, *emit_func.STATEMENTS, Intrinsic.INTERRUPT]) == Counter(Intrinsic)


def test_every_name_the_checker_accepts_names_an_intrinsic() -> None:
    owned = [names for owner, names in METHOD_OWNERS.items() if owner not in ("int", "float")]
    accepted = set().union(*owned, BUILTINS - LOOP_BUILTINS)
    rewritten = {"items", "keys", "values", "remove", "isinstance", "open", "format", "ascii", "callable", "pow"}
    assert accepted - {i.value for i in Intrinsic} == rewritten


def test_every_number_method_names_a_runtime_function() -> None:
    runtime = header("core/math_funcs.h")
    for native in (*INT_METHODS.values(), *FLOAT_METHODS.values()):
        assert f" {native.c}(" in runtime


def test_each_exception_typethon_knows_has_a_c_code_and_a_python_type() -> None:
    runtime, extension = header("core/exceptions.h"), "".join(map(header, EXTENSION))
    for name in LIBRARIES.exceptions:
        code = emit_func.error_code(name)
        placed = name in LIBRARIES.error_homes or f"[{code}] = &PyExc_{name}," in extension
        assert f"    {code},\n" in runtime and placed


STEPS = re.compile(r"^static \S+ tt_(?:step|resume)_[^;\n]*\{\n(.*?)^\}", re.MULTILINE | re.DOTALL)
SUSPENDED = [path for path in PROGRAMS if re.search(r"\basync def\b|\byield\b", path.read_text())]


@pytest.mark.parametrize("path", SUSPENDED, ids=lambda p: p.stem)
def test_what_a_suspended_function_lends_stands_in_its_frame(path: Path) -> None:
    assert [
        found for body in STEPS.findall(generated_c(path)) for found in re.findall(r"= &\(tt_\w+\)\{.*", body)
    ] == []


LAID_OUT = """
import argparse

class Point:
    def __init__(self, x: int) -> None:
        self.x: int = x

def point(text: str) -> Point:
    return Point(int(text))

def main() -> None:
    parser = argparse.ArgumentParser(prog="tool")
    parser.add_argument("--at", type=KIND)
    print(parser.parse_args().at is None)

"""


def locals_laying_out(kind: str) -> list[str]:
    code = driver.to_c(LAID_OUT.replace("KIND", kind) + GUARD).text
    body = code.split("static tt_str tt_fn__argp_lay_text(")[-1].split("\n}\n")[0]
    return re.findall(r"^    (\S.* _\d+);$", body, re.MULTILINE)


def test_a_function_checked_first_for_a_repr_that_fails_keeps_no_local_of_that_check() -> None:
    assert locals_laying_out("point") == locals_laying_out("int") != []
