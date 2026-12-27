import os
import platform
import subprocess
import sys
from functools import cache as once
from pathlib import Path

import pytest
from support import cache
from support.native import MODULE, TIMEOUT, extension_c, link_c

from typethon import driver

DARWIN = sys.platform == "darwin"
LIBRARIES = (
    ("libclang_rt.asan_osx_dynamic.dylib",)
    if DARWIN
    else ("libclang_rt.asan.so", f"libclang_rt.asan-{platform.machine()}.so")
)
LOADED = "DYLD_INSERT_LIBRARIES" if DARWIN else "LD_PRELOAD"
FLAGS = [*driver.SANITIZE_FLAGS, *([] if DARWIN else ["-shared-libasan"]), "-O1", "-g0"]


@once
def sanitizer() -> Path | None:
    def found(name: str) -> Path:
        command = [*driver.c_compiler(), f"-print-file-name={name}"]
        return Path(subprocess.run(command, check=True, capture_output=True, text=True).stdout.strip())

    return next((path for path in map(found, LIBRARIES) if path.is_file()), None)


def with_sanitizer(caller: str, workdir: Path) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "PYTHONPATH": str(workdir), LOADED: str(sanitizer()), "PYTHONMALLOC": "malloc"}
    env["ASAN_OPTIONS"] = "detect_leaks=0"
    python = str(Path(sys.executable).resolve())
    return subprocess.run(
        [python, "-"], input=caller, env=env, check=False, capture_output=True, text=True, timeout=TIMEOUT
    )


def sanitized_flags() -> list[str]:
    if sanitizer() is None:
        pytest.skip("the C compiler has no address sanitizer to load into Python; run with CC=clang")
    return [*driver.extension_flags(), *FLAGS]


def run_sanitized(module: str, caller: str, workdir: Path, *flags: str) -> subprocess.CompletedProcess[str]:
    built = [*sanitized_flags(), *flags]
    code, _ = extension_c(module, "mod", None)

    def run() -> subprocess.CompletedProcess[str]:
        workdir.mkdir(exist_ok=True)
        link_c(code, built, workdir / MODULE)
        return with_sanitizer(caller, workdir)

    return cache.observed("module_run", (cache.host(), cache.toolchain(), code, built, caller), run)


def sanitized_lines(module: str, caller: str, workdir: Path, *flags: str) -> list[str]:
    done = run_sanitized(module, caller, workdir, *flags)
    assert not done.returncode and not done.stderr, f"{done.stdout}{done.stderr}"
    return done.stdout.splitlines()
