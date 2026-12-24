import subprocess
from pathlib import Path

from support import grouped
from support.joined import joined
from support.native import SANITIZED

from typethon.codegen.headers import CProgram

HEAD = """#include <stdio.h>
static const char tt_literals[] = "{pool}";
static const char *tt_literal(int at, int n, int c) {{
    return &tt_literals[at + n * 0 + c * 0];
}}
"""
SHARED = "static int tt_twice(int n) {\n    return n * 2;\n}\n"
MAIN = """int main(void) {{
    printf("%.{size}s %d\\n", tt_literal(128, {size}, {size}), {value});
    return 0;
}}
"""


def program(word: str, body: str, value: str) -> str:
    ascii_part = "".join(f"\\{i:03o}" for i in range(128))
    return HEAD.format(pool=ascii_part + word) + body + MAIN.format(size=len(word), value=value)


def add(n: int) -> str:
    return f"static int tt_add(int n) {{\n    return tt_twice(n) + {n};\n}}\n"


def linked(codes: dict[str, str], folder: Path) -> Path:
    out = folder / "group"
    grouped.link([grouped.Member(name, CProgram(code, ()), SANITIZED) for name, code in codes.items()], out)
    return out


def test_a_definition_that_two_programs_share_is_written_once_and_one_that_differs_twice() -> None:
    codes = [program("one", SHARED + add(1), "tt_add(1)"), program("two", SHARED + add(2), "tt_add(1)")]
    text, entries = joined(codes, "main")
    assert (text.count("int tt_twice("), text.count("int tt_add"), len(set(entries))) == (1, 2, 2)


def test_each_program_of_a_joined_file_prints_what_it_prints_alone(tmp_path: Path) -> None:
    codes = {f"p{i}": program(f"word{i}", SHARED + add(i // 2), f"tt_add({i})") for i in range(4)}
    out = linked(codes, tmp_path)
    for i, name in enumerate(codes):
        (tmp_path / name).symlink_to(out)
        done = subprocess.run([tmp_path / name], check=True, capture_output=True, text=True)
        assert done.stdout == f"word{i} {i * 2 + i // 2}\n"


def test_a_program_does_not_get_a_definition_that_only_its_neighbour_has(tmp_path: Path) -> None:
    codes = {"whole": program("a", SHARED + add(1), "tt_add(1)"), "lacking": program("b", "", "tt_twice(1)")}
    assert not linked(codes, tmp_path).exists()
