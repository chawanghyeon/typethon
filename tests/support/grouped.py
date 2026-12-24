import functools
import os
import shlex
import subprocess
import tempfile
from collections.abc import Callable, Iterable, Sequence
from contextlib import suppress
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import TypeVar

from support import cache
from support.joined import joined
from support.reached import reached

from typethon import driver
from typethon.codegen.headers import CProgram
from typethon.diagnostics.errors import CompileError

SIZE = 32
PICK = "TYPETHON_TEST_MEMBER"
CHOSEN: set[object] = set()
PROGRAM = """#include <string.h>
DECLARED
int main(int argc, char **argv) {
    const char *slash = strrchr(argv[0], '/'), *name = slash ? slash + 1 : argv[0];
PICKED
    return 127;
}
"""
MODULE = """#include <Python.h>
DECLARED
PyMODINIT_FUNC PyInit_mod(void) {
    const char *name = getenv("TYPETHON_TEST_MEMBER");
PICKED
    return NULL;
}
"""
T = TypeVar("T")


@dataclass(frozen=True)
class Member:
    name: str
    code: CProgram
    flags: list[str]

    @property
    def module(self) -> bool:
        return "-shared" in self.flags

    @cached_property
    def key(self) -> str:
        return cache.digest(cache.toolchain(), self.name, reached(self.code.text), self.code.link, self.flags)

    @property
    def picked(self) -> str:
        return self.key if self.module else self.name


def shelved(member: Member) -> Path | None:
    held = cache.load(cache.place("shelf", member.key))
    built = None if held is None else Path(held.decode())
    if built is None or not built.exists():
        return None
    os.utime(built)
    return built


def settled(member: Member) -> bool:
    return cache.load(cache.place("ran", member.key)) is not None or shelved(member) is not None


def put(member: Member, out: Path) -> None:
    cache.PENDING[cache.place("ran", member.key)] = b"ran"
    built = shelved(member)
    if built is None:
        driver.compile_c(member.code, out.with_suffix(".c"), member.flags, out)
    else:
        out.unlink(missing_ok=True)
        out.symlink_to(built)


def refusal(flags: Iterable[str], *rest: object) -> str:
    given = [*driver.c_compiler(), *flags, *shlex.split(os.environ.get("CFLAGS", "")), *map(str, rest)]
    done = subprocess.run(given, check=False, capture_output=True, text=True)
    return "" if done.returncode == 0 else done.stderr or "the C compiler failed"


def neighbours(wanted: T, others: Sequence[T]) -> Sequence[T]:
    at = others.index(wanted) // SIZE * SIZE
    return others[at : at + SIZE]


def accepted_alone(member: Member, folder: str) -> bool:
    text = Path(folder, "alone.c")
    text.write_text(member.code.text)
    return not refusal(member.flags, "-Wno-unused-command-line-argument", "-fsyntax-only", text)


def dispatcher(entries: list[tuple[str, str]], module: bool) -> str:
    result, given, passed = ("PyObject *", "void", "") if module else ("int ", "int argc, char **argv", "argc, argv")
    declared = dict.fromkeys(f"{result}{entry}({given});" for _, entry in entries)
    picked = [f'    if (!strcmp(name, "{name}")) return {entry}({passed});' for name, entry in entries]
    return (MODULE if module else PROGRAM).replace("DECLARED", "\n".join(declared)).replace("PICKED", "\n".join(picked))


def joined_c(codes: list[str], entry: str) -> tuple[str, list[str]]:
    return cache.computed("joined", (joining(), codes, entry), lambda: joined(codes, entry))


@functools.cache
def joining() -> str:
    return cache.digest_files([Path(__file__).with_name("joined.py")], cache.ROOT)


def link(members: list[Member], out: Path) -> None:
    module = members[0].module
    with tempfile.TemporaryDirectory() as folder, cache.replacing(out) as part:
        text, start = Path(folder, "members.c"), Path(folder, "start.c")
        code, entries = joined_c([member.code.text for member in members], "PyInit_mod" if module else "main")
        text.write_text(code)
        picked = [member.picked for member in members]
        start.write_text(dispatcher(list(zip(picked, entries, strict=True)), module))
        libraries = dict.fromkeys(flag for member in members for flag in member.code.link)
        refused = refusal(members[0].flags, start, text, "-o", part, "-lm", *libraries)
        if refused:
            assert not all(accepted_alone(member, folder) for member in members), refused
            return
    for member in members:
        cache.store(cache.place("shelf", member.key), str(out).encode())


def accepted(others: Iterable[T], member: Callable[[T], Member]) -> list[Member]:
    found: list[Member] = []
    for other in others:
        with suppress(CompileError):
            found.append(member(other))
    return found


def build_together(wanted: T, others: Sequence[T], member: Callable[[T], Member]) -> None:
    first = member(wanted)
    if settled(first):
        return
    others = [other for other in others if not CHOSEN or other in CHOSEN or other == wanted]
    beside = neighbours(wanted, others)
    place = cache.digest(others.index(beside[0]), first.module, first.flags)
    with cache.alone(cache.place("group", place), wait=False) as first_here:
        near = accepted(beside, member) if first_here else []
        waiting = [m for m in near if m.flags == first.flags and not settled(m)]
        if len(waiting) > 1:
            link(waiting, cache.place("group", cache.digest([m.key for m in waiting])))
