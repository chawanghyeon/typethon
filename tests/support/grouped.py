import fcntl
import os
import shlex
import subprocess
import tempfile
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TypeVar

from support import cache
from support.reached import reached

from typethon import driver
from typethon.codegen.headers import CProgram

SIZE = 16
PICK = "TYPETHON_TEST_MEMBER"
LINKED = ("-shared", "-undefined", "dynamic_lookup")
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

    @property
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


def compiles(flags: Iterable[str], *rest: object) -> bool:
    given = [*driver.c_compiler(), *flags, *shlex.split(os.environ.get("CFLAGS", "")), *map(str, rest)]
    return subprocess.run(given, check=False, capture_output=True).returncode == 0


def compiled(member: Member, number: int, folder: Path) -> Path | None:
    text, made = folder / f"{number}.c", folder / f"{number}.o"
    text.write_text(member.code.text)
    renamed = f"-D{'PyInit_mod' if member.module else 'main'}=member_{number}"
    flags = [flag for flag in member.flags if flag not in LINKED]
    return made if compiles(flags, renamed, "-c", text, "-o", made) else None


def dispatcher(names: dict[int, str], module: bool) -> str:
    result, given, passed = ("PyObject *", "void", "") if module else ("int ", "int argc, char **argv", "argc, argv")
    declared = [f"{result}member_{i}({given});" for i in names]
    picked = [f'    if (!strcmp(name, "{name}")) return member_{i}({passed});' for i, name in names.items()]
    return (MODULE if module else PROGRAM).replace("DECLARED", "\n".join(declared)).replace("PICKED", "\n".join(picked))


def link(members: list[Member], out: Path) -> None:
    with tempfile.TemporaryDirectory() as made:
        folder, first = Path(made), members[0]
        objects = {i: o for i, m in enumerate(members) if (o := compiled(m, i, folder)) is not None}
        start, part = folder / "start.c", out.with_name(f"{out.name}.{os.getpid()}")
        start.write_text(dispatcher({i: members[i].picked for i in objects}, first.module))
        libraries = dict.fromkeys(flag for i in objects for flag in members[i].code.link)
        out.parent.mkdir(parents=True, exist_ok=True)
        if compiles(first.flags, start, *objects.values(), "-o", part, "-lm", *libraries):
            part.replace(out)
            for i in objects:
                cache.store(cache.place("shelf", members[i].key), str(out).encode())


def build_together(wanted: T, others: Sequence[T], member: Callable[[T], Member]) -> None:
    first = member(wanted)
    if settled(first):
        return
    at = others.index(wanted) // SIZE * SIZE
    lock = cache.place("group", cache.digest(at, first.module, first.flags)).with_suffix(".lock")
    lock.parent.mkdir(parents=True, exist_ok=True)
    with lock.open("w") as held:
        try:
            fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        waiting = [m for m in map(member, others[at : at + SIZE]) if not settled(m)]
        if len(waiting) > 1:
            link(waiting, cache.place("group", cache.digest([m.key for m in waiting])))
